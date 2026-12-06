"""Every way money moves in the prototype. Each function posts to the ledger and records readable facts.

Nothing here talks to the language model. The confirm endpoint calls these after the person approved.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.catalog import ensure_merchant_codes, user_label
from app.config_loader import load_fees
from app.ledger import (
    FEE_INCOME,
    SIMULATOR_BANK,
    LedgerError,
    Line,
    balance_of,
    cash_code,
    ensure_account,
    ensure_system_accounts,
    post_entry,
    require_account,
    wallet_code,
)
from app.models import (
    Campaign,
    Device,
    FamilyLink,
    Guardianship,
    JournalEntry,
    Loan,
    LoanInstallment,
    MerchantProfile,
    PaymentLink,
    SavingsGoal,
    TransactionMeta,
    User,
)
from app.wallets import (
    get_wallet_balance,
    has_active_guardian,
    linked_family,
    open_wallet,
    post_welcome_deposit,
    transfer_fee_millimes,
    transfer_funds,
)

LOANS_RECEIVABLE = "loans_receivable"
SANDBOX_ENDOWMENT_MILLIMES = 100_000
DEMO_PIN = "1234"
ACTION_TTL = timedelta(minutes=10)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def book_of(user: User) -> str:
    return "sandbox" if user.sandbox_mode else "live"


def hash_pin(user_id: str, pin: str) -> str:
    return hashlib.sha256(f"sb-demo:{user_id}:{pin}".encode()).hexdigest()


def verify_pin(user: User, pin: str | None) -> bool:
    return bool(pin) and user.pin_hash is not None and secrets.compare_digest(user.pin_hash, hash_pin(user.id, pin))


def ensure_demo_pins(session: Session) -> None:
    for user in session.scalars(select(User).where(User.pin_hash.is_(None))).all():
        user.pin_hash = hash_pin(user.id, DEMO_PIN)
    session.flush()


def reference_of(entry: JournalEntry) -> str:
    return entry.id.replace("-", "")[:8].upper()


def ensure_core(session: Session) -> None:
    ensure_system_accounts(session, "live")
    ensure_account(session, code=LOANS_RECEIVABLE, book="live", kind="asset")
    ensure_merchant_codes(session)


def ensure_sandbox(session: Session, user: User) -> None:
    ensure_system_accounts(session, "sandbox")
    open_wallet(session, user, "sandbox")
    key = f"sandbox-endow:{user.id}"
    if session.scalar(select(JournalEntry.id).where(JournalEntry.idempotency_key == key)) is None:
        post_entry(
            session,
            book="sandbox",
            idempotency_key=key,
            kind="opening",
            memo="Play money",
            lines=[
                Line(SIMULATOR_BANK, "debit", SANDBOX_ENDOWMENT_MILLIMES),
                Line(wallet_code(user.id), "credit", SANDBOX_ENDOWMENT_MILLIMES),
            ],
            actor_type="system",
            reason_codes=["SANDBOX_ENDOWMENT"],
        )


def balance(session: Session, user: User, book: str | None = None) -> int:
    book = book or book_of(user)
    if book == "sandbox":
        ensure_sandbox(session, user)
    else:
        open_wallet(session, user, "live")
    return get_wallet_balance(session, user.id, book)


def assert_can_spend(session: Session, user: User, book: str) -> None:
    if book == "live":
        if user.status != "active":
            raise LedgerError("WALLET_INACTIVE", "This wallet cannot spend yet.")
        if user.is_minor and not has_active_guardian(session, user.id):
            raise LedgerError("GUARDIAN_REQUIRED", "A minor needs an active guardian.")


def _record(
    session: Session,
    entry: JournalEntry,
    *,
    category: str,
    amount: int,
    from_user: User | None = None,
    to_user: User | None = None,
    from_label: str = "",
    to_label: str = "",
    fee: int = 0,
    family: bool = False,
) -> TransactionMeta:
    existing = session.scalar(select(TransactionMeta).where(TransactionMeta.entry_id == entry.id))
    if existing is not None:
        return existing
    meta = TransactionMeta(
        entry_id=entry.id,
        category=category,
        from_user_id=None if from_user is None else from_user.id,
        to_user_id=None if to_user is None else to_user.id,
        from_label=from_label,
        to_label=to_label,
        amount_millimes=amount,
        fee_millimes=fee,
        family=family,
    )
    session.add(meta)
    session.flush()
    return meta


@dataclass
class MoveResult:
    entry: JournalEntry
    reference: str
    fee_millimes: int = 0
    balance_after: int = 0
    facts: dict[str, object] = field(default_factory=dict)


def _result(session: Session, entry: JournalEntry, user: User, book: str, fee: int = 0, **facts: object) -> MoveResult:
    return MoveResult(
        entry=entry,
        reference=reference_of(entry),
        fee_millimes=fee,
        balance_after=balance(session, user, book),
        facts=dict(facts),
    )


def do_transfer(
    session: Session, *, key: str, sender: User, recipient: User, amount: int, memo: str, book: str, correlation_id: str
) -> MoveResult:
    assert_can_spend(session, sender, book)
    fee, _codes = transfer_fee_millimes(session, sender.id, recipient.id, book)
    family = book == "live" and linked_family(session, sender.id, recipient.id)
    if book == "sandbox":
        ensure_sandbox(session, sender)
        ensure_sandbox(session, recipient)
    entry = transfer_funds(
        session,
        sender=sender,
        recipient=recipient,
        amount_millimes=amount,
        idempotency_key=key,
        book=book,
        memo=memo,
        correlation_id=correlation_id,
    )
    _record(
        session,
        entry,
        category="family" if family else "p2p",
        amount=amount,
        from_user=sender,
        to_user=recipient,
        from_label=sender.display_name,
        to_label=recipient.display_name,
        fee=fee,
        family=family,
    )
    return _result(session, entry, sender, book, fee, recipient=recipient.display_name, family=family)


def _wallet_to_wallet(
    session: Session,
    *,
    key: str,
    sender: User,
    recipient: User,
    amount: int,
    kind: str,
    category: str,
    book: str,
    correlation_id: str,
    memo: str = "",
    reason: str = "",
) -> MoveResult:
    assert_can_spend(session, sender, book)
    if sender.id == recipient.id:
        raise LedgerError("SELF_TRANSFER", "Choose another person.")
    if book == "sandbox":
        ensure_sandbox(session, sender)
        ensure_sandbox(session, recipient)
    else:
        open_wallet(session, sender, "live")
        open_wallet(session, recipient, "live")
    if get_wallet_balance(session, sender.id, book) < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    entry = post_entry(
        session,
        book=book,
        idempotency_key=key,
        kind=kind,
        lines=[Line(wallet_code(sender.id), "debit", amount), Line(wallet_code(recipient.id), "credit", amount)],
        memo=memo,
        actor_type="user",
        actor_id=sender.id,
        actor_user_id=sender.id,
        reason_codes=[reason or kind.upper()],
        correlation_id=correlation_id,
    )
    to_label = user_label(session, recipient)
    _record(
        session,
        entry,
        category=category,
        amount=amount,
        from_user=sender,
        to_user=recipient,
        from_label=sender.display_name,
        to_label=to_label,
    )
    return _result(session, entry, sender, book, recipient=to_label)


def do_merchant_payment(
    session: Session, *, key: str, sender: User, merchant: MerchantProfile, amount: int, book: str, correlation_id: str
) -> MoveResult:
    recipient = session.get(User, merchant.user_id)
    return _wallet_to_wallet(
        session,
        key=key,
        sender=sender,
        recipient=recipient,
        amount=amount,
        kind="merchant_payment",
        category="merchant",
        book=book,
        correlation_id=correlation_id,
        reason="MERCHANT_QR",
    )


def do_payment_link(
    session: Session, *, key: str, payer: User, link: PaymentLink, book: str, correlation_id: str
) -> MoveResult:
    if link.status != "open":
        raise LedgerError("LINK_NOT_OPEN", "This link was already paid or closed.")
    recipient = session.get(User, link.merchant_user_id)
    result = _wallet_to_wallet(
        session,
        key=key,
        sender=payer,
        recipient=recipient,
        amount=link.amount_millimes,
        kind="payment_link",
        category="merchant",
        book=book,
        correlation_id=correlation_id,
        memo=link.description[:80],
        reason="PAYMENT_LINK",
    )
    if book == "live":
        link.status = "paid"
        link.paid_by_user_id = payer.id
    return result


def _wallet_to_bank(
    session: Session,
    *,
    key: str,
    user: User,
    amount: int,
    kind: str,
    category: str,
    label: str,
    book: str,
    correlation_id: str,
    memo: str = "",
) -> MoveResult:
    assert_can_spend(session, user, book)
    if book == "sandbox":
        ensure_sandbox(session, user)
    else:
        open_wallet(session, user, "live")
    if get_wallet_balance(session, user.id, book) < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    entry = post_entry(
        session,
        book=book,
        idempotency_key=key,
        kind=kind,
        lines=[Line(wallet_code(user.id), "debit", amount), Line(SIMULATOR_BANK, "credit", amount)],
        memo=memo,
        actor_type="user",
        actor_id=user.id,
        actor_user_id=user.id,
        reason_codes=[kind.upper()],
        correlation_id=correlation_id,
    )
    _record(session, entry, category=category, amount=amount, from_user=user, from_label=user.display_name, to_label=label)
    return _result(session, entry, user, book, label=label)


def do_bill(
    session: Session, *, key: str, user: User, biller_label: str, amount: int, reference: str, book: str, correlation_id: str
) -> MoveResult:
    return _wallet_to_bank(
        session,
        key=key,
        user=user,
        amount=amount,
        kind="bill_payment",
        category="bill",
        label=biller_label,
        book=book,
        correlation_id=correlation_id,
        memo=f"ref {reference}"[:80],
    )


def do_recharge(
    session: Session, *, key: str, user: User, provider_label: str, phone: str, amount: int, book: str, correlation_id: str
) -> MoveResult:
    return _wallet_to_bank(
        session,
        key=key,
        user=user,
        amount=amount,
        kind="recharge",
        category="recharge",
        label=provider_label,
        book=book,
        correlation_id=correlation_id,
        memo=f"{phone}"[:80],
    )


def savings_balance(session: Session, goal: SavingsGoal) -> int:
    code = f"savings:{goal.id}"
    try:
        return balance_of(session, code, goal.book)
    except LedgerError:
        return 0


def do_savings_deposit(
    session: Session, *, key: str, user: User, goal: SavingsGoal, amount: int, book: str, correlation_id: str
) -> MoveResult:
    assert_can_spend(session, user, book)
    if goal.book != book:
        raise LedgerError("GOAL_BOOK_MISMATCH", "This goal belongs to the other mode.")
    if book == "sandbox":
        ensure_sandbox(session, user)
    ensure_account(session, code=f"savings:{goal.id}", book=book, kind="liability", owner_user_id=user.id)
    if get_wallet_balance(session, user.id, book) < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    entry = post_entry(
        session,
        book=book,
        idempotency_key=key,
        kind="savings_deposit",
        lines=[Line(wallet_code(user.id), "debit", amount), Line(f"savings:{goal.id}", "credit", amount)],
        actor_type="user",
        actor_id=user.id,
        actor_user_id=user.id,
        reason_codes=["SAVINGS_DEPOSIT"],
        correlation_id=correlation_id,
    )
    _record(session, entry, category="savings", amount=amount, from_user=user, from_label=user.display_name, to_label=goal.name)
    return _result(
        session, entry, user, book, goal=goal.name, saved=savings_balance(session, goal), target=goal.target_millimes
    )


def do_savings_withdraw(
    session: Session, *, key: str, user: User, goal: SavingsGoal, amount: int, book: str, correlation_id: str
) -> MoveResult:
    assert_can_spend(session, user, book)
    if savings_balance(session, goal) < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough saved in this goal.")
    entry = post_entry(
        session,
        book=book,
        idempotency_key=key,
        kind="savings_withdrawal",
        lines=[Line(f"savings:{goal.id}", "debit", amount), Line(wallet_code(user.id), "credit", amount)],
        actor_type="user",
        actor_id=user.id,
        actor_user_id=user.id,
        reason_codes=["SAVINGS_WITHDRAWAL"],
        correlation_id=correlation_id,
    )
    _record(session, entry, category="savings", amount=amount, to_user=user, from_label=goal.name, to_label=user.display_name)
    return _result(session, entry, user, book, goal=goal.name)


def installment_plan(principal: int, tenor_days: int, start: datetime) -> list[tuple[datetime, int]]:
    count = 2 if tenor_days <= 30 else 4
    step = max(1, tenor_days // count)
    base = principal // count
    amounts = [base] * count
    amounts[-1] += principal - base * count
    return [(start + timedelta(days=step * (index + 1)), amounts[index]) for index in range(count)]


def open_loan(session: Session, user_id: str) -> Loan | None:
    return session.scalar(select(Loan).where(Loan.user_id == user_id, Loan.status == "open"))


def loan_outstanding(session: Session, loan: Loan) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(LoanInstallment.amount_millimes), 0)).where(
            LoanInstallment.loan_id == loan.id, LoanInstallment.paid_at.is_(None)
        )
    )
    return int(total or 0)


def do_credit_disbursement(
    session: Session,
    *,
    key: str,
    user: User,
    amount: int,
    tenor_days: int,
    score: int,
    correlation_id: str,
    now: datetime | None = None,
) -> MoveResult:
    now = now or utcnow()
    ensure_core(session)
    open_wallet(session, user, "live")
    if open_loan(session, user.id) is not None:
        raise LedgerError("OPEN_CREDIT", "There is already an open loan.")
    entry = post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="credit_disbursement",
        lines=[Line(LOANS_RECEIVABLE, "debit", amount), Line(wallet_code(user.id), "credit", amount)],
        memo="Simulated partner loan",
        actor_type="system",
        actor_user_id=user.id,
        reason_codes=["CREDIT_DISBURSED"],
        correlation_id=correlation_id,
    )
    loan = Loan(user_id=user.id, principal_millimes=amount, tenor_days=tenor_days, score_at_grant=score, created_at=now)
    session.add(loan)
    session.flush()
    plan = installment_plan(amount, tenor_days, now)
    for index, (due, part) in enumerate(plan, start=1):
        session.add(LoanInstallment(loan_id=loan.id, seq=index, due_at=due, amount_millimes=part))
    _record(session, entry, category="credit", amount=amount, to_user=user, from_label="Partner lender", to_label=user.display_name)
    session.flush()
    return _result(session, entry, user, "live", due=plan[-1][0].date().isoformat(), loan_id=loan.id)


def next_installments(session: Session, loan: Loan) -> list[LoanInstallment]:
    return list(
        session.scalars(
            select(LoanInstallment)
            .where(LoanInstallment.loan_id == loan.id, LoanInstallment.paid_at.is_(None))
            .order_by(LoanInstallment.seq)
        ).all()
    )


def do_repayment(
    session: Session, *, key: str, user: User, count: int | None, correlation_id: str, now: datetime | None = None
) -> MoveResult:
    loan = open_loan(session, user.id)
    if loan is None:
        raise LedgerError("NO_OPEN_CREDIT", "There is no open loan.")
    due = next_installments(session, loan)
    chosen = due if count is None else due[: max(1, count)]
    amount = sum(item.amount_millimes for item in chosen)
    open_wallet(session, user, "live")
    if get_wallet_balance(session, user.id, "live") < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    entry = post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="credit_repayment",
        lines=[Line(wallet_code(user.id), "debit", amount), Line(LOANS_RECEIVABLE, "credit", amount)],
        actor_type="user",
        actor_id=user.id,
        actor_user_id=user.id,
        reason_codes=["CREDIT_REPAID"],
        correlation_id=correlation_id,
    )
    paid_at = now or utcnow()
    for item in chosen:
        item.paid_at = paid_at
    left = loan_outstanding(session, loan)
    if left == 0:
        loan.status = "repaid"
    _record(session, entry, category="credit", amount=amount, from_user=user, from_label=user.display_name, to_label="Partner lender")
    session.flush()
    return _result(session, entry, user, "live", left=left, closed=left == 0)


def _agent_till(session: Session, agent: User) -> str:
    code = cash_code(agent.id)
    require_account(session, code, "live")
    return code


def do_cash_in(
    session: Session, *, key: str, agent: User, customer: User, amount: int, correlation_id: str
) -> MoveResult:
    till = _agent_till(session, agent)
    open_wallet(session, customer, "live")
    if customer.status != "active":
        raise LedgerError("WALLET_INACTIVE", "This wallet is not active yet.")
    entry = post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="cash_in",
        lines=[Line(till, "debit", amount), Line(wallet_code(customer.id), "credit", amount)],
        actor_type="user",
        actor_id=agent.id,
        actor_user_id=customer.id,
        reason_codes=["CASH_IN"],
        correlation_id=correlation_id,
    )
    _record(session, entry, category="cash_in", amount=amount, from_user=agent, to_user=customer, from_label=f"Agent {agent.display_name}", to_label=customer.display_name)
    return _result(session, entry, customer, "live", customer=customer.display_name)


def do_cash_out(
    session: Session, *, key: str, agent: User, customer: User, amount: int, correlation_id: str
) -> MoveResult:
    till = _agent_till(session, agent)
    assert_can_spend(session, customer, "live")
    open_wallet(session, customer, "live")
    if get_wallet_balance(session, customer.id, "live") < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    if balance_of(session, till, "live") < amount:
        raise LedgerError("AGENT_TILL_LOW", "The agent does not have enough cash.")
    entry = post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="cash_out",
        lines=[Line(wallet_code(customer.id), "debit", amount), Line(till, "credit", amount)],
        actor_type="user",
        actor_id=agent.id,
        actor_user_id=customer.id,
        reason_codes=["CASH_OUT"],
        correlation_id=correlation_id,
    )
    _record(session, entry, category="cash_out", amount=amount, from_user=customer, to_user=agent, from_label=customer.display_name, to_label=f"Agent {agent.display_name}")
    return _result(session, entry, customer, "live", customer=customer.display_name)


def simulate_bill_default(user_id: str, biller_code: str, reference: str | None = None) -> int:
    from app.catalog import simulate_bill_millimes

    return simulate_bill_millimes(user_id, biller_code, reference)


def premium_active(user: User, now: datetime | None = None) -> bool:
    until = user.premium_until
    if until is None:
        return False
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return until > (now or utcnow())


def do_premium(
    session: Session, *, key: str, user: User, plan: str, correlation_id: str, now: datetime | None = None
) -> MoveResult:
    fees = load_fees()
    price = fees.premium_yearly_millimes if plan == "yearly" else fees.premium_monthly_millimes
    days = 365 if plan == "yearly" else 30
    assert_can_spend(session, user, "live")
    open_wallet(session, user, "live")
    if get_wallet_balance(session, user.id, "live") < price:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    entry = post_entry(
        session,
        book="live",
        idempotency_key=key,
        kind="premium_subscription",
        lines=[Line(wallet_code(user.id), "debit", price), Line(FEE_INCOME, "credit", price)],
        actor_type="user",
        actor_id=user.id,
        actor_user_id=user.id,
        reason_codes=["PREMIUM"],
        correlation_id=correlation_id,
    )
    start = now or utcnow()
    if premium_active(user, start) and user.premium_until is not None:
        current = user.premium_until if user.premium_until.tzinfo else user.premium_until.replace(tzinfo=timezone.utc)
        start = max(start, current)
    user.premium_until = start + timedelta(days=days)
    _record(session, entry, category="premium", amount=price, from_user=user, from_label=user.display_name, to_label="Premium")
    return _result(session, entry, user, "live", plan=plan, until=user.premium_until.date().isoformat())


def active_campaign(session: Session) -> Campaign | None:
    return session.scalar(select(Campaign).where(Campaign.status == "active").order_by(Campaign.name))


def issue_welcome(session: Session, user: User, correlation_id: str | None = None) -> int:
    """Post the ad-funded welcome deposit once. Returns the amount, or 0 when there is none."""
    campaign = active_campaign(session)
    if campaign is None:
        return 0
    try:
        entry = post_welcome_deposit(
            session,
            user=user,
            campaign=campaign,
            idempotency_key=f"welcome:{user.id}",
            correlation_id=correlation_id,
        )
    except LedgerError as error:
        if error.reason_code in {"WELCOME_ALREADY_POSTED", "INSUFFICIENT_FUNDS"}:
            return 0
        raise
    amount = load_fees().welcome_deposit_millimes
    advertiser = session.get(User, campaign.advertiser_user_id)
    _record(session, entry, category="welcome", amount=amount, from_user=advertiser, to_user=user, from_label=campaign.name, to_label=user.display_name)
    return amount


def do_guardian_approval(
    session: Session, *, guardian: User, minor: User, correlation_id: str
) -> dict[str, object]:
    link = session.scalar(
        select(Guardianship).where(Guardianship.minor_user_id == minor.id, Guardianship.guardian_user_id == guardian.id)
    )
    if link is None:
        raise LedgerError("NOT_GUARDIAN", "You are not the guardian of this account.")
    link.status = "active"
    family = session.scalar(
        select(FamilyLink).where(FamilyLink.inviter_id == guardian.id, FamilyLink.invitee_id == minor.id)
    )
    if family is None:
        family = FamilyLink(inviter_id=guardian.id, invitee_id=minor.id, status="active")
        session.add(family)
    family.status = "active"
    minor.status = "active"
    session.flush()
    welcome = issue_welcome(session, minor, correlation_id)
    return {"welcome_millimes": welcome, "minor": minor.display_name}


def do_family_accept(session: Session, *, invitee: User, inviter: User) -> None:
    link = session.scalar(
        select(FamilyLink).where(FamilyLink.inviter_id == inviter.id, FamilyLink.invitee_id == invitee.id)
    )
    if link is None:
        raise LedgerError("NO_INVITE", "There is no invitation from this person.")
    link.status = "active"
    session.flush()


def normalize_phone(raw: str) -> str:
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits.startswith("216") and len(digits) == 11:
        digits = digits[3:]
    if len(digits) != 8:
        raise LedgerError("BAD_PHONE", "A Tunisian number has 8 digits.")
    return "+216" + digits


def next_device_code(session: Session) -> str:
    count = int(session.scalar(select(func.count()).select_from(Device)) or 0)
    code = f"SB-KEY-{count + 1:04d}"
    while session.scalar(select(Device.id).where(Device.public_code == code)) is not None:
        count += 1
        code = f"SB-KEY-{count + 1:04d}"
    return code


def register_user(
    session: Session,
    *,
    phone: str,
    name: str,
    role: str,
    region_code: str | None = None,
    guardian_phone: str | None = None,
    cin_last4: str | None = None,
    trade_name: str | None = None,
    with_keychain: bool = False,
) -> User:
    if role not in {"student", "parent", "artisan", "elder", "customer", "merchant"}:
        raise LedgerError("BAD_ROLE", "This role cannot register here.")
    name = (name or "").strip()
    if not name or len(name) > 40:
        raise LedgerError("BAD_NAME", "Give a name of up to 40 characters.")
    number = normalize_phone(phone)
    if session.scalar(select(User.id).where(User.phone == number)) is not None:
        raise LedgerError("PHONE_TAKEN", "This number already has a wallet.")
    guardian = None
    if guardian_phone:
        guardian = session.scalar(select(User).where(User.phone == normalize_phone(guardian_phone)))
        if guardian is None:
            raise LedgerError("GUARDIAN_NOT_FOUND", "The guardian needs a wallet first.")
    user = User(
        phone=number,
        display_name=name,
        role=role,
        is_minor=guardian is not None,
        status="inactive" if guardian is not None else "active",
        region_code=region_code,
        cin_last4=cin_last4 if cin_last4 and cin_last4.isdigit() and len(cin_last4) == 4 else None,
    )
    session.add(user)
    session.flush()
    user.pin_hash = hash_pin(user.id, DEMO_PIN)
    ensure_core(session)
    open_wallet(session, user, "live")
    if guardian is not None:
        session.add(Guardianship(minor_user_id=user.id, guardian_user_id=guardian.id, status="pending"))
        session.add(FamilyLink(inviter_id=guardian.id, invitee_id=user.id, status="pending"))
    if role in {"artisan", "merchant"} and trade_name:
        session.add(
            MerchantProfile(user_id=user.id, trade_name=trade_name.strip()[:80], category="craft", region_code=region_code or "tunis")
        )
    if with_keychain or role == "elder":
        session.add(Device(user_id=user.id, public_code=next_device_code(session), kind="qr"))
    session.flush()
    ensure_merchant_codes(session)
    if guardian is None:
        issue_welcome(session, user)
    return user


def count_user_transactions(session: Session, user_id: str, book: str = "live") -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(TransactionMeta)
            .join(JournalEntry, JournalEntry.id == TransactionMeta.entry_id)
            .where(
                (TransactionMeta.from_user_id == user_id) | (TransactionMeta.to_user_id == user_id),
                TransactionMeta.category.notin_(("welcome",)),
                JournalEntry.book == book,
            )
        )
        or 0
    )
