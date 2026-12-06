"""Confirm and cancel. The only place where a proposed action touches the ledger."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import behaviour
from app.credit import decide
from app.ledger import LedgerError
from app.limits import check_limits
from app.models import (
    Device,
    MerchantProfile,
    PaymentLink,
    PendingAction,
    SavingsGoal,
    TransactionMeta,
    User,
)
from app.money_ops import (
    MoveResult,
    do_bill,
    do_cash_in,
    do_cash_out,
    do_credit_disbursement,
    do_guardian_approval,
    do_family_accept,
    do_merchant_payment,
    do_payment_link,
    do_premium,
    do_recharge,
    do_repayment,
    do_savings_deposit,
    do_savings_withdraw,
    do_transfer,
    utcnow,
    verify_pin,
)
from app.catalog import biller_by_code
from app.phrases import say
from app.risk import needs_ack
from app.tools import fmt


@dataclass
class Outcome:
    ok: bool
    status: str
    error_code: str | None = None
    message: str = ""
    result: dict = field(default_factory=dict)
    reactions: list[dict] = field(default_factory=list)
    replayed: bool = False


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def pending_for(session: Session, user: User) -> list[PendingAction]:
    return list(
        session.scalars(
            select(PendingAction)
            .where(PendingAction.user_id == user.id, PendingAction.status == "pending")
            .order_by(PendingAction.created_at.desc())
        ).all()
    )


def summary_of(action: PendingAction) -> dict:
    data = json.loads(action.summary_json)
    data["status"] = action.status
    return data


def cancel(session: Session, user: User, action_id: str, now: datetime | None = None) -> Outcome:
    action = session.get(PendingAction, action_id)
    if action is None or user.id not in {action.user_id, action.proposer_user_id}:
        return Outcome(False, "missing", "ACTION_NOT_FOUND")
    if action.status != "pending":
        return Outcome(action.status == "cancelled", action.status, None if action.status == "cancelled" else "ACTION_CLOSED")
    action.status = "cancelled"
    action.resolved_at = now or utcnow()
    session.flush()
    behaviour.handle_event(session, user, "cancel", 1, now)
    return Outcome(True, "cancelled", message=say("cancelled", user.locale))


def _execute(session: Session, action: PendingAction, owner: User, proposer: User, now: datetime) -> MoveResult | dict:
    args = json.loads(action.args_json)
    key = f"action:{action.id}"
    corr = action.correlation_id
    book = action.book
    tool = action.tool
    amount = int(args.get("amount_millimes") or 0)
    if tool == "create_transfer":
        recipient = session.get(User, args["recipient_id"])
        check_limits(session, owner, amount, book, now)
        return do_transfer(session, key=key, sender=owner, recipient=recipient, amount=amount, memo=args.get("memo", ""), book=book, correlation_id=corr)
    if tool == "pay_merchant_qr":
        merchant = session.get(MerchantProfile, args["merchant_id"])
        check_limits(session, owner, amount, book, now)
        return do_merchant_payment(session, key=key, sender=owner, merchant=merchant, amount=amount, book=book, correlation_id=corr)
    if tool == "pay_bill":
        biller = biller_by_code(args["biller"])
        check_limits(session, owner, amount, book, now)
        return do_bill(session, key=key, user=owner, biller_label=biller.label, amount=amount, reference=args.get("reference", ""), book=book, correlation_id=corr)
    if tool == "recharge_phone":
        provider = biller_by_code(args["provider"])
        check_limits(session, owner, amount, book, now)
        return do_recharge(session, key=key, user=owner, provider_label=provider.label, phone=args["phone"], amount=amount, book=book, correlation_id=corr)
    if tool in {"deposit_savings", "withdraw_savings"}:
        goal = session.get(SavingsGoal, args["goal_id"])
        if goal is None or goal.user_id != owner.id:
            raise LedgerError("NO_GOAL", "No such goal.")
        fn = do_savings_deposit if tool == "deposit_savings" else do_savings_withdraw
        return fn(session, key=key, user=owner, goal=goal, amount=amount, book=book, correlation_id=corr)
    if tool == "pay_payment_link":
        link = session.scalar(select(PaymentLink).where(PaymentLink.code == args["code"]))
        if link is None:
            raise LedgerError("LINK_NOT_OPEN", "This link was already paid or closed.")
        check_limits(session, owner, link.amount_millimes, book, now)
        return do_payment_link(session, key=key, payer=owner, link=link, book=book, correlation_id=corr)
    if tool == "request_credit":
        decision = decide(session, owner, None, now)
        if not decision.eligible or amount > (decision.limit_millimes or 0):
            raise LedgerError(decision.reason_codes[0] if not decision.eligible else "LIMIT_EXCEEDED", "Credit is not available now.")
        return do_credit_disbursement(session, key=key, user=owner, amount=amount, tenor_days=decision.tenor_days or 30, score=decision.score, correlation_id=corr, now=now)
    if tool == "repay_credit":
        return do_repayment(session, key=key, user=owner, count=args.get("installments"), correlation_id=corr, now=now)
    if tool == "subscribe_premium":
        return do_premium(session, key=key, user=owner, plan=args["plan"], correlation_id=corr, now=now)
    if tool in {"cash_in", "cash_out"}:
        agent = session.get(User, args["agent_id"])
        customer = session.get(User, args["customer_id"])
        if tool == "cash_out":
            check_limits(session, customer, amount, "live", now)
        fn = do_cash_in if tool == "cash_in" else do_cash_out
        return fn(session, key=key, agent=agent, customer=customer, amount=amount, correlation_id=corr)
    if tool == "pay_keychain":
        device = session.scalar(select(Device).where(Device.public_code == args["device_code"]))
        if device is None or device.status != "active":
            raise LedgerError("DEVICE_BLOCKED", "This keychain is blocked.")
        merchant = session.get(MerchantProfile, args["merchant_id"])
        check_limits(session, owner, amount, "live", now)
        return do_merchant_payment(session, key=key, sender=owner, merchant=merchant, amount=amount, book="live", correlation_id=corr)
    if tool == "approve_family_link":
        other = session.get(User, args["person_id"])
        if args.get("guardian"):
            return do_guardian_approval(session, guardian=owner, minor=other, correlation_id=corr)
        do_family_accept(session, invitee=owner, inviter=other)
        return {"person": other.display_name}
    raise LedgerError("UNKNOWN_TOOL", tool)


def _day_month_year(iso: str) -> str:
    """2027-01-04 -> 04/01/2027, the way dates are written in Tunisia."""
    parts = str(iso)[:10].split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 else str(iso)


def done_message(action: PendingAction, facts: dict, owner: User, locale: str) -> str:
    tool = action.tool
    balance = fmt(facts.get("balanceAfterMillimes", 0))
    args = json.loads(action.args_json)
    amount = fmt(int(facts.get("amountMillimes", 0)))
    name = facts.get("counterparty", "")
    if tool == "create_transfer":
        return say("done_transfer", locale, amount=amount, name=name, balance=balance)
    if tool in {"pay_merchant_qr", "pay_keychain"}:
        return say("done_merchant", locale, amount=amount, name=name, balance=balance)
    if tool == "pay_payment_link":
        return say("done_merchant", locale, amount=amount, name=name, balance=balance)
    if tool == "pay_bill":
        return say("done_bill", locale, amount=amount, name=name, balance=balance)
    if tool == "recharge_phone":
        return say("done_recharge", locale, amount=amount, name=name or args.get("phone", ""), balance=balance)
    if tool == "deposit_savings":
        return say("done_savings", locale, amount=amount, name=name, saved=fmt(facts.get("savedMillimes", 0)), target=fmt(facts.get("targetMillimes", 0)))
    if tool == "withdraw_savings":
        return say("done_savings_out", locale, amount=amount, name=name, balance=balance)
    if tool == "request_credit":
        return say("done_credit", locale, amount=amount, date=_day_month_year(facts.get("due", "")))
    if tool == "repay_credit":
        return say("done_repay_all", locale) if facts.get("closed") else say("done_repay", locale, amount=amount, left=fmt(facts.get("left", 0)))
    if tool == "subscribe_premium":
        return say("done_premium", locale)
    if tool == "cash_in":
        return say("done_cash_in", locale, amount=amount, name=name, balance=balance)
    if tool == "cash_out":
        return say("done_cash_out", locale, amount=amount, name=name, balance=balance)
    if tool == "approve_family_link":
        if facts.get("welcomeMillimes"):
            return say("done_family", locale, name=name, welcome=fmt(facts["welcomeMillimes"]))
        return say("done_family_plain", locale, name=name)
    return say("done_generic", locale, balance=balance)


def confirm(
    session: Session,
    confirmer: User,
    action_id: str,
    *,
    pin: str | None = None,
    acknowledge_risk: bool = False,
    now: datetime | None = None,
) -> Outcome:
    now = now or utcnow()
    action = session.get(PendingAction, action_id)
    if action is None:
        return Outcome(False, "missing", "ACTION_NOT_FOUND")
    allowed = confirmer.id == action.user_id or (action.requires_pin and confirmer.id == action.proposer_user_id)
    if not allowed:
        return Outcome(False, "missing", "ACTION_NOT_FOUND")
    owner = session.get(User, action.user_id)
    proposer = session.get(User, action.proposer_user_id)
    locale = confirmer.locale
    if action.status == "confirmed":
        result = json.loads(action.result_json or "{}")
        return Outcome(True, "confirmed", message=result.get("message", ""), result=result, replayed=True)
    if action.status != "pending":
        return Outcome(False, action.status, "ACTION_CLOSED")
    if _aware(action.expires_at) < now:
        action.status = "expired"
        action.resolved_at = now
        session.flush()
        return Outcome(False, "expired", "ACTION_EXPIRED")
    flags = json.loads(action.risk_flags_json)
    if needs_ack(flags) and not acknowledge_risk:
        return Outcome(False, "pending", "ACK_REQUIRED", message=say("need_button", locale))
    if action.requires_pin and not verify_pin(owner, pin):
        return Outcome(False, "pending", "BAD_PIN")
    try:
        with session.begin_nested():
            outcome = _execute(session, action, owner, proposer, now)
    except LedgerError as error:
        action.status = "failed"
        action.error_code = error.reason_code
        action.resolved_at = now
        session.flush()
        return Outcome(False, "failed", error.reason_code, message=str(error))
    summary = json.loads(action.summary_json)
    facts: dict = {
        "tool": action.tool,
        "counterparty": summary.get("counterparty", ""),
        "amountMillimes": summary.get("amountMillimes", 0),
        "book": action.book,
    }
    meta = None
    if isinstance(outcome, MoveResult):
        facts.update(
            {
                "reference": outcome.reference,
                "entryId": outcome.entry.id,
                "feeMillimes": outcome.fee_millimes,
                "balanceAfterMillimes": outcome.balance_after,
                **{k: v for k, v in outcome.facts.items() if k in {"saved", "target", "due", "left", "closed", "plan", "until"}},
            }
        )
        if "saved" in outcome.facts:
            facts["savedMillimes"] = outcome.facts["saved"]
            facts["targetMillimes"] = outcome.facts["target"]
        meta = session.scalar(select(TransactionMeta).where(TransactionMeta.entry_id == outcome.entry.id))
    else:
        facts.update({k: v for k, v in outcome.items() if k.endswith("millimes") or k in {"person", "minor"}})
        if "welcome_millimes" in outcome:
            facts["welcomeMillimes"] = outcome["welcome_millimes"]
        facts["counterparty"] = outcome.get("minor") or outcome.get("person") or facts["counterparty"]
    message = done_message(action, facts, owner, locale)
    facts["message"] = message
    action.status = "confirmed"
    action.result_json = json.dumps(facts, ensure_ascii=False)
    action.resolved_at = now
    session.flush()
    reactions: list[dict] = []
    if action.book == "live":
        for person, reaction in behaviour.after_money_event(session, owner, action.tool, meta, now):
            if person.id == confirmer.id:
                reactions.append(behaviour.reaction_payload(reaction, locale))
                reaction.seen_at = now
    return Outcome(True, "confirmed", message=message, result=facts, reactions=reactions)
