"""Aggregated views for advertisers/investors and for Kashy ops.

Nothing here lists a person. Any group smaller than K_MIN is folded into "other", so a small
region or a single customer can never be picked out of a table.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ledger import balance_of, campaign_code
from app.models import (
    BehaviourReaction,
    Campaign,
    JournalEntry,
    Loan,
    LoanInstallment,
    MerchantProfile,
    TransactionMeta,
    User,
)
from app.money_ops import utcnow

K_MIN = 3
CUSTOMER_ROLES = {"student", "parent", "artisan", "elder", "customer", "merchant"}


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def fold_small(counts: dict[str, int], k: int = K_MIN) -> list[dict]:
    """Groups under k are merged into one 'other' row, and 'other' is hidden if it is still under k."""
    rows = [{"key": key, "count": count} for key, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if count >= k]
    other = sum(count for count in counts.values() if count < k)
    if other >= k:
        rows.append({"key": "other", "count": other})
    return rows


def _customers(session: Session) -> list[User]:
    return list(session.scalars(select(User).where(User.role.in_(CUSTOMER_ROLES))).all())


def _live_rows(session: Session, since: datetime):
    return session.execute(
        select(TransactionMeta, JournalEntry.created_at)
        .join(JournalEntry, JournalEntry.id == TransactionMeta.entry_id)
        .where(JournalEntry.book == "live", JournalEntry.created_at >= since)
    ).all()


def advertiser_view(session: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    campaigns = session.scalars(select(Campaign).where(Campaign.status == "active")).all()
    welcome_rows = session.execute(
        select(TransactionMeta, JournalEntry.created_at)
        .join(JournalEntry, JournalEntry.id == TransactionMeta.entry_id)
        .where(TransactionMeta.category == "welcome", JournalEntry.book == "live")
    ).all()
    users = {u.id: u for u in _customers(session)}
    region_counts: Counter[str] = Counter()
    kind_counts: Counter[str] = Counter()
    spent = 0
    for meta, _created in welcome_rows:
        spent += meta.amount_millimes
        person = users.get(meta.to_user_id or "")
        if person is None:
            continue
        region_counts[person.region_code or "unknown"] += 1
        kind_counts["student" if person.role == "student" or person.is_minor else "family" if person.role == "parent" else "other"] += 1
    budget_left = 0
    for campaign in campaigns:
        budget_left += balance_of(session, campaign_code(campaign.id), "live")
    since = now - timedelta(days=30)
    rows = _live_rows(session, since)
    shops = {m.user_id: m for m in session.scalars(select(MerchantProfile)).all()}
    shop_counts: Counter[str] = Counter()
    for meta, _created in rows:
        if meta.category == "merchant" and meta.to_user_id in shops:
            shop_counts[shops[meta.to_user_id].category] += 1
    welcomed = len(welcome_rows)
    active_after = 0
    welcomed_ids = {meta.to_user_id for meta, _ in welcome_rows}
    for meta, _created in rows:
        if meta.from_user_id in welcomed_ids and meta.category in {"merchant", "bill", "recharge", "p2p", "family"}:
            active_after += 1
    return {
        "k": K_MIN,
        "campaigns": [c.name for c in campaigns],
        "welcomeDeposits": welcomed,
        "spentMillimes": spent,
        "budgetLeftMillimes": budget_left,
        "byRegion": fold_small(dict(region_counts)),
        "byAudience": fold_small(dict(kind_counts)),
        "merchantCategories30d": fold_small(dict(shop_counts)),
        "usageAfterWelcome30d": active_after,
        "impressions": {"value": welcomed * 12, "simulated": True},
        "note": "Aggregated. Groups under 3 people are merged. Impressions are simulated in this prototype.",
    }


def ops_view(session: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    customers = _customers(session)
    rows = _live_rows(session, now - timedelta(days=60))
    first_tx: dict[str, datetime] = {}
    counts: Counter[str] = Counter()
    active7: set[str] = set()
    active30: set[str] = set()
    cash_volume = 0
    wallet_volume = 0
    for meta, created in rows:
        created = _aware(created)
        if meta.category == "welcome":
            continue
        for uid in {meta.from_user_id, meta.to_user_id} - {None}:
            counts[uid] += 1
            if uid not in first_tx or created < first_tx[uid]:
                first_tx[uid] = created
            if created >= now - timedelta(days=7):
                active7.add(uid)
            if created >= now - timedelta(days=30):
                active30.add(uid)
        if meta.category in {"cash_in", "cash_out"}:
            cash_volume += meta.amount_millimes
        elif meta.category in {"merchant", "bill", "recharge", "p2p", "family"}:
            wallet_volume += meta.amount_millimes
    ids = {u.id for u in customers}
    registered = len(customers)
    activated = len(ids & set(first_tx))
    repeat = len([uid for uid in ids if counts[uid] >= 3])
    region_active: Counter[str] = Counter()
    for u in customers:
        if u.id in active30:
            region_active[u.region_code or "unknown"] += 1
    loans = session.scalars(select(Loan)).all()
    paid = session.scalar(select(func.count()).select_from(LoanInstallment).where(LoanInstallment.paid_at.is_not(None))) or 0
    due = session.scalar(select(func.count()).select_from(LoanInstallment)) or 0
    risk_alerts = session.scalar(select(func.count()).select_from(BehaviourReaction).where(BehaviourReaction.signal == "risk")) or 0
    gaming = session.scalar(select(func.count()).select_from(TransactionMeta).where(TransactionMeta.gaming.is_(True))) or 0
    total_volume = cash_volume + wallet_volume
    return {
        "k": K_MIN,
        "funnel": [
            {"step": "registered", "count": registered},
            {"step": "first_transaction", "count": activated},
            {"step": "repeat_3_plus", "count": repeat},
            {"step": "active_30d", "count": len(ids & active30)},
        ],
        "retention": {"active7d": len(ids & active7), "active30d": len(ids & active30)},
        "cashVsWallet": {
            "cashMillimes": cash_volume,
            "walletMillimes": wallet_volume,
            "walletShare": round(wallet_volume / total_volume, 2) if total_volume else 0,
        },
        "activeByRegion": fold_small(dict(region_active)),
        "credit": {"loansIssued": len(loans), "installmentsPaid": paid, "installmentsTotal": due, "simulatedLender": True},
        "safety": {"riskAlerts": risk_alerts, "gamingFlagged": gaming},
        "note": "Prototype with simulated money and seeded history.",
    }
