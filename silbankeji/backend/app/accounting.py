"""The accountant's views: activity with running balance, monthly summary, receipts."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ledger import LedgerError, wallet_code
from app.models import JournalEntry, JournalLine, LedgerAccount, TransactionMeta, User
from app.money_ops import balance, reference_of

KIND_LABELS = {
    "opening": "Opening balance",
    "welcome_deposit": "Welcome deposit",
    "credit_disbursement": "Loan",
    "credit_repayment": "Loan repayment",
    "premium_subscription": "Premium",
}


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _label_for(user: User, meta: TransactionMeta | None, entry: JournalEntry, outgoing: bool) -> str:
    if meta is not None:
        label = meta.to_label if outgoing else meta.from_label
        if label:
            return label
    return KIND_LABELS.get(entry.kind, entry.kind.replace("_", " "))


def activity(session: Session, user: User, book: str, limit: int = 30, offset: int = 0) -> list[dict]:
    current = balance(session, user, book)
    rows = session.execute(
        select(JournalEntry, JournalLine, TransactionMeta)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .join(LedgerAccount, LedgerAccount.id == JournalLine.account_id)
        .outerjoin(TransactionMeta, TransactionMeta.entry_id == JournalEntry.id)
        .where(LedgerAccount.code == wallet_code(user.id), JournalEntry.book == book)
        .order_by(JournalEntry.created_at.desc(), JournalEntry.id.desc())
    ).all()
    out: list[dict] = []
    running = current
    for entry, line, meta in rows:
        signed = line.amount_millimes if line.side == "credit" else -line.amount_millimes
        item = {
            "id": entry.id,
            "reference": reference_of(entry),
            "kind": entry.kind,
            "category": meta.category if meta else entry.kind,
            "label": _label_for(user, meta, entry, signed < 0),
            "signedMillimes": signed,
            "amountMillimes": meta.amount_millimes if meta else abs(signed),
            "feeMillimes": meta.fee_millimes if meta else 0,
            "memo": entry.memo,
            "createdAt": _aware(entry.created_at).isoformat(),
            "balanceAfterMillimes": running,
            "family": bool(meta and meta.family),
            "gaming": bool(meta and meta.gaming),
            "book": book,
        }
        out.append(item)
        running -= signed
    return out[offset : offset + limit]


def summary(session: Session, user: User, book: str, now: datetime | None = None) -> dict:
    now = _aware(now) if now else datetime.now(timezone.utc)
    # A rolling 30 days, not the calendar month: on the 2nd of the month a calendar window is empty.
    month_start = (now - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
    items = [i for i in activity(session, user, book, limit=1000) if i["kind"] not in {"opening"}]
    month = [i for i in items if datetime.fromisoformat(i["createdAt"]) >= month_start]
    income = sum(i["signedMillimes"] for i in month if i["signedMillimes"] > 0 and i["category"] not in {"credit"})
    spent = -sum(i["signedMillimes"] for i in month if i["signedMillimes"] < 0 and i["category"] not in {"savings", "credit"})
    by_category: dict[str, int] = defaultdict(int)
    for i in month:
        if i["signedMillimes"] < 0 and i["category"] not in {"savings", "credit"}:
            by_category[i["category"]] += -i["signedMillimes"]
    top = max(by_category.items(), key=lambda pair: pair[1])[0] if by_category else None
    daily: dict[str, dict[str, int]] = {}
    for offset in range(29, -1, -1):
        day = (now - timedelta(days=offset)).date().isoformat()
        daily[day] = {"in": 0, "out": 0}
    for i in items:
        day = datetime.fromisoformat(i["createdAt"]).date().isoformat()
        if day in daily and i["category"] not in {"credit", "savings"}:
            daily[day]["in" if i["signedMillimes"] > 0 else "out"] += abs(i["signedMillimes"])
    sales = [i for i in month if i["category"] == "merchant" and i["signedMillimes"] > 0]
    customers = {i["label"] for i in sales}
    best_day = None
    if sales:
        totals: dict[str, int] = defaultdict(int)
        for i in sales:
            totals[datetime.fromisoformat(i["createdAt"]).date().isoformat()] += i["signedMillimes"]
        best_day = max(totals.items(), key=lambda pair: pair[1])
    return {
        "monthStart": month_start.date().isoformat(),
        "incomeMillimes": income,
        "spentMillimes": spent,
        "netMillimes": income - spent,
        "byCategory": [{"category": key, "millimes": value} for key, value in sorted(by_category.items(), key=lambda p: -p[1])],
        "topCategory": top,
        "transactionCount": len(month),
        "daily": [{"day": day, "inMillimes": v["in"], "outMillimes": v["out"]} for day, v in daily.items()],
        "sales": {
            "totalMillimes": sum(i["signedMillimes"] for i in sales),
            "count": len(sales),
            "customers": len(customers),
            "averageMillimes": (sum(i["signedMillimes"] for i in sales) // len(sales)) if sales else 0,
            "bestDay": None if best_day is None else {"day": best_day[0], "millimes": best_day[1]},
        },
    }


def receipt(session: Session, user: User, entry_id: str) -> dict:
    entry = session.get(JournalEntry, entry_id)
    if entry is None:
        raise LedgerError("NOT_FOUND", "No such receipt.")
    meta = session.scalar(select(TransactionMeta).where(TransactionMeta.entry_id == entry.id))
    mine = session.scalar(
        select(JournalLine)
        .join(LedgerAccount, LedgerAccount.id == JournalLine.account_id)
        .where(JournalLine.entry_id == entry.id, LedgerAccount.code == wallet_code(user.id))
    )
    if mine is None:
        raise LedgerError("NOT_ALLOWED", "This receipt is not yours.")
    signed = mine.amount_millimes if mine.side == "credit" else -mine.amount_millimes
    return {
        "reference": reference_of(entry),
        "kind": entry.kind,
        "book": entry.book,
        "createdAt": _aware(entry.created_at).isoformat(),
        "from": meta.from_label if meta else "",
        "to": meta.to_label if meta else "",
        "amountMillimes": meta.amount_millimes if meta else abs(signed),
        "feeMillimes": meta.fee_millimes if meta else 0,
        "totalMillimes": abs(signed),
        "direction": "in" if signed > 0 else "out",
        "memo": entry.memo,
    }
