from __future__ import annotations

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.config_loader import load_fees
from app.ledger import (
    FEE_INCOME,
    Line,
    LedgerError,
    balance_of,
    campaign_code,
    ensure_account,
    post_entry,
    wallet_code,
)
from app.models import Campaign, FamilyLink, Guardianship, JournalEntry, JournalLine, LedgerAccount, User


def open_wallet(session: Session, user: User, book: str = "live") -> LedgerAccount:
    return ensure_account(
        session,
        code=wallet_code(user.id),
        book=book,
        kind="liability",
        owner_user_id=user.id,
    )


def get_wallet_balance(session: Session, user_id: str, book: str = "live") -> int:
    return balance_of(session, wallet_code(user_id), book)


def linked_family(session: Session, left_id: str, right_id: str) -> bool:
    link = session.scalar(
        select(FamilyLink.id).where(
            FamilyLink.status == "active",
            or_(
                and_(FamilyLink.inviter_id == left_id, FamilyLink.invitee_id == right_id),
                and_(FamilyLink.inviter_id == right_id, FamilyLink.invitee_id == left_id),
            ),
        )
    )
    return link is not None


def has_active_guardian(session: Session, minor_id: str) -> bool:
    row = session.scalar(
        select(Guardianship.id).where(
            Guardianship.minor_user_id == minor_id,
            Guardianship.status == "active",
        )
    )
    return row is not None


def transfer_fee_millimes(session: Session, sender_id: str, recipient_id: str, book: str) -> tuple[int, list[str]]:
    if book == "sandbox":
        return 0, ["SANDBOX"]
    if linked_family(session, sender_id, recipient_id):
        return 0, ["FAMILY_FREE"]
    return load_fees().p2p_other_millimes, ["P2P_FEE"]


def transfer_funds(
    session: Session,
    *,
    sender: User,
    recipient: User,
    amount_millimes: int,
    idempotency_key: str,
    book: str = "live",
    memo: str = "",
    correlation_id: str | None = None,
) -> JournalEntry:
    if isinstance(amount_millimes, bool) or not isinstance(amount_millimes, int) or amount_millimes <= 0:
        raise LedgerError("NON_POSITIVE_AMOUNT", "Amounts are positive whole millimes.")
    if sender.id == recipient.id:
        raise LedgerError("SELF_TRANSFER", "Choose another person.")
    if book == "live":
        if sender.status != "active":
            raise LedgerError("WALLET_INACTIVE", "This wallet cannot send yet.")
        if sender.is_minor and not has_active_guardian(session, sender.id):
            raise LedgerError("GUARDIAN_REQUIRED", "A minor needs an active guardian before sending.")
    fee, reason_codes = transfer_fee_millimes(session, sender.id, recipient.id, book)
    open_wallet(session, sender, book)
    open_wallet(session, recipient, book)
    available = get_wallet_balance(session, sender.id, book)
    if available < amount_millimes + fee:
        raise LedgerError("INSUFFICIENT_FUNDS", "There is not enough money in this wallet.")
    lines = [
        Line(wallet_code(sender.id), "debit", amount_millimes + fee),
        Line(wallet_code(recipient.id), "credit", amount_millimes),
    ]
    if fee:
        lines.append(Line(FEE_INCOME, "credit", fee))
    return post_entry(
        session,
        book=book,
        idempotency_key=idempotency_key,
        kind="transfer",
        lines=lines,
        memo=memo,
        actor_type="user",
        actor_id=sender.id,
        actor_user_id=sender.id,
        reason_codes=reason_codes,
        correlation_id=correlation_id,
    )


def welcome_already_posted(session: Session, user_id: str, book: str = "live") -> bool:
    code = wallet_code(user_id)
    account = session.scalar(
        select(LedgerAccount.id).where(LedgerAccount.code == code, LedgerAccount.book == book)
    )
    if account is None:
        return False
    found = session.scalar(
        select(JournalEntry.id)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .where(
            JournalEntry.kind == "welcome_deposit",
            JournalEntry.book == book,
            JournalLine.account_id == account,
        )
        .limit(1)
    )
    return found is not None


def post_welcome_deposit(
    session: Session,
    *,
    user: User,
    campaign: Campaign,
    idempotency_key: str,
    book: str = "live",
    correlation_id: str | None = None,
) -> JournalEntry:
    existing = session.scalar(select(JournalEntry).where(JournalEntry.idempotency_key == idempotency_key))
    amount = load_fees().welcome_deposit_millimes
    if amount <= 0:
        raise LedgerError("NON_POSITIVE_AMOUNT", "The welcome deposit is not configured.")
    open_wallet(session, user, book)
    ensure_account(
        session,
        code=campaign_code(campaign.id),
        book=book,
        kind="liability",
        campaign_id=campaign.id,
    )
    if existing is None and welcome_already_posted(session, user.id, book):
        raise LedgerError("WELCOME_ALREADY_POSTED", "This wallet already received a welcome deposit.")
    if existing is None and balance_of(session, campaign_code(campaign.id), book) < amount:
        raise LedgerError("INSUFFICIENT_FUNDS", "The welcome budget is used up.")
    return post_entry(
        session,
        book=book,
        idempotency_key=idempotency_key,
        kind="welcome_deposit",
        lines=[
            Line(campaign_code(campaign.id), "debit", amount),
            Line(wallet_code(user.id), "credit", amount),
        ],
        memo="",
        actor_type="system",
        actor_user_id=user.id,
        reason_codes=["WELCOME_DEPOSIT"],
        correlation_id=correlation_id,
    )
