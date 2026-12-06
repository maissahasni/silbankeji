from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, JournalEntry, JournalLine, LedgerAccount

BOOKS = frozenset({"live", "sandbox"})
KINDS = frozenset({"asset", "liability", "income", "equity"})
SIDES = frozenset({"debit", "credit"})
NORMAL_CREDIT = frozenset({"liability", "income", "equity"})

SIMULATOR_BANK = "simulator_bank"
OPENING_EQUITY = "opening_equity"
FEE_INCOME = "fee_income"
MEMO_LIMIT = 140


class LedgerError(Exception):
    def __init__(self, reason_code: str, message: str) -> None:
        self.reason_code = reason_code
        super().__init__(message)


@dataclass(frozen=True)
class Line:
    account_code: str
    side: str
    amount_millimes: int


def wallet_code(user_id: str) -> str:
    return f"wallet:{user_id}"


def campaign_code(campaign_id: str) -> str:
    return f"campaign:{campaign_id}"


def cash_code(user_id: str) -> str:
    return f"cash:{user_id}"


def clean_memo(memo: str | None) -> str:
    cleaned = "".join(ch for ch in (memo or "") if ord(ch) >= 32).strip()
    if len(cleaned) > MEMO_LIMIT:
        raise LedgerError("MEMO_TOO_LONG", "The note is longer than 140 characters.")
    return cleaned


def ensure_account(
    session: Session,
    *,
    code: str,
    book: str,
    kind: str,
    owner_user_id: str | None = None,
    campaign_id: str | None = None,
) -> LedgerAccount:
    if book not in BOOKS:
        raise LedgerError("INVALID_BOOK", "The book must be live or sandbox.")
    if kind not in KINDS:
        raise LedgerError("INVALID_KIND", "Unknown account kind.")
    existing = session.scalar(
        select(LedgerAccount).where(LedgerAccount.code == code, LedgerAccount.book == book)
    )
    if existing is not None:
        if existing.kind != kind:
            raise LedgerError("ACCOUNT_KIND_MISMATCH", "This account already exists with another kind.")
        return existing
    account = LedgerAccount(
        code=code,
        book=book,
        kind=kind,
        owner_user_id=owner_user_id,
        campaign_id=campaign_id,
    )
    session.add(account)
    session.flush()
    return account


def ensure_system_accounts(session: Session, book: str = "live") -> None:
    ensure_account(session, code=SIMULATOR_BANK, book=book, kind="asset")
    ensure_account(session, code=OPENING_EQUITY, book=book, kind="equity")
    ensure_account(session, code=FEE_INCOME, book=book, kind="income")


def require_account(session: Session, code: str, book: str) -> LedgerAccount:
    account = session.scalar(
        select(LedgerAccount).where(LedgerAccount.code == code, LedgerAccount.book == book)
    )
    if account is None:
        raise LedgerError("UNKNOWN_ACCOUNT", f"No account {code} in the {book} book.")
    return account


def balance_of(session: Session, code: str, book: str = "live") -> int:
    account = require_account(session, code, book)
    return _normal_balance(session, account)


def _normal_balance(session: Session, account: LedgerAccount) -> int:
    debit = session.scalar(
        select(func.coalesce(func.sum(JournalLine.amount_millimes), 0)).where(
            JournalLine.account_id == account.id,
            JournalLine.side == "debit",
        )
    )
    credit = session.scalar(
        select(func.coalesce(func.sum(JournalLine.amount_millimes), 0)).where(
            JournalLine.account_id == account.id,
            JournalLine.side == "credit",
        )
    )
    if account.kind == "asset":
        return int(debit) - int(credit)
    return int(credit) - int(debit)


def book_totals(session: Session, book: str | None = None) -> tuple[int, int]:
    debit_query = select(func.coalesce(func.sum(JournalLine.amount_millimes), 0)).where(JournalLine.side == "debit")
    credit_query = select(func.coalesce(func.sum(JournalLine.amount_millimes), 0)).where(JournalLine.side == "credit")
    if book is not None:
        debit_query = debit_query.join(JournalEntry, JournalEntry.id == JournalLine.entry_id).where(
            JournalEntry.book == book
        )
        credit_query = credit_query.join(JournalEntry, JournalEntry.id == JournalLine.entry_id).where(
            JournalEntry.book == book
        )
    return int(session.scalar(debit_query) or 0), int(session.scalar(credit_query) or 0)


def post_entry(
    session: Session,
    *,
    book: str,
    idempotency_key: str,
    kind: str,
    lines: list[Line],
    memo: str = "",
    actor_type: str = "system",
    actor_id: str | None = None,
    actor_user_id: str | None = None,
    reason_codes: list[str] | None = None,
    correlation_id: str | None = None,
) -> JournalEntry:
    if book not in BOOKS:
        raise LedgerError("INVALID_BOOK", "The book must be live or sandbox.")
    if not idempotency_key or not idempotency_key.strip():
        raise LedgerError("IDEMPOTENCY_KEY_REQUIRED", "Every posting needs an idempotency key.")
    cleaned_memo = clean_memo(memo)
    _validate_lines(lines)
    digest = _payload_hash(book, kind, cleaned_memo, lines)
    existing = session.scalar(select(JournalEntry).where(JournalEntry.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.payload_hash != digest:
            raise LedgerError(
                "IDEMPOTENCY_CONFLICT",
                "This idempotency key was already used for a different posting.",
            )
        return existing

    resolved: list[tuple[LedgerAccount, Line]] = []
    for line in lines:
        account = require_account(session, line.account_code, book)
        resolved.append((account, line))

    entry = JournalEntry(
        book=book,
        idempotency_key=idempotency_key.strip(),
        kind=kind,
        actor_user_id=actor_user_id,
        memo=cleaned_memo,
        payload_hash=digest,
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    session.add(entry)
    session.flush()
    for account, line in resolved:
        session.add(
            JournalLine(
                entry_id=entry.id,
                account_id=account.id,
                side=line.side,
                amount_millimes=line.amount_millimes,
            )
        )
    session.add(
        AuditLog(
            actor_type=actor_type,
            actor_id=actor_id,
            user_id=actor_user_id,
            action="ledger.post",
            tool_name=None,
            reason_codes=json.dumps(reason_codes or []),
            correlation_id=entry.correlation_id,
            input_hash=digest,
        )
    )
    session.flush()
    return entry


def _validate_lines(lines: list[Line]) -> None:
    if len(lines) < 2:
        raise LedgerError("TOO_FEW_LINES", "A posting needs at least two lines.")
    debit = 0
    credit = 0
    for line in lines:
        amount = line.amount_millimes
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise LedgerError("NON_POSITIVE_AMOUNT", "Amounts are positive whole millimes.")
        if line.side not in SIDES:
            raise LedgerError("INVALID_SIDE", "A line is either a debit or a credit.")
        if line.side == "debit":
            debit += amount
        else:
            credit += amount
    if debit != credit:
        raise LedgerError("UNBALANCED", "Debits and credits must match.")


def _payload_hash(book: str, kind: str, memo: str, lines: list[Line]) -> str:
    canonical = {
        "book": book,
        "kind": kind,
        "memo": memo,
        "lines": sorted(
            [
                {
                    "account_code": line.account_code,
                    "side": line.side,
                    "amount_millimes": line.amount_millimes,
                }
                for line in lines
            ],
            key=lambda item: (item["account_code"], item["side"], item["amount_millimes"]),
        ),
    }
    raw = json.dumps(canonical, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()
