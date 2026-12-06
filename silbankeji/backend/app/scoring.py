"""Transparent, rule-based score. Weights and targets come from config/scoring.yaml.

Only real wallet use counts. Family transfers feed the family component only, circular
transfers and tiny bursts are excluded, sandbox play money is never read, and the premium
bonus is capped. Every number comes with a reason code.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config_loader import load_behaviour, load_scoring
from app.models import JournalEntry, TransactionMeta, User

SCORING_CATEGORIES = ("sales", "merchant", "bill", "recharge", "savings", "p2p")
TIP_FOR = {
    "transaction_count": "tip_tx",
    "regularity": "tip_weeks",
    "counterparty_diversity": "tip_people",
    "family_network": "tip_family",
    "category_variety": "tip_categories",
}
COMPONENT_VALUE_KEY = {
    "transaction_count": "transaction_count",
    "regularity": "active_weeks",
    "counterparty_diversity": "counterparties",
    "family_network": "family_members",
    "category_variety": "categories",
}


@dataclass
class Component:
    key: str
    points: float
    max_points: int
    value: int
    target: int
    code: str


@dataclass
class ScoreResult:
    score: int
    components: list[Component]
    reason_codes: list[str]
    gaming: bool
    circular_pairs: int
    tiny_burst: bool
    premium_bonus: int
    weakest: str | None
    window_days: int
    detail: dict[str, int] = field(default_factory=dict)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _load(session: Session, user_id: str, since: datetime):
    rows = session.execute(
        select(TransactionMeta, JournalEntry.created_at)
        .join(JournalEntry, JournalEntry.id == TransactionMeta.entry_id)
        .where(
            JournalEntry.book == "live",
            JournalEntry.created_at >= since,
            (TransactionMeta.from_user_id == user_id) | (TransactionMeta.to_user_id == user_id),
        )
        .order_by(JournalEntry.created_at)
    ).all()
    return [(meta, _aware(moment)) for meta, moment in rows]


def detect_gaming(session: Session, user_id: str, rows: list, now: datetime) -> tuple[int, bool]:
    """Mark circular transfers and tiny bursts. Returns (circular pairs, tiny burst found)."""
    config = load_scoring()
    behaviour = load_behaviour()
    window = timedelta(hours=config.circular_window_hours)
    transfers = [(meta, moment) for meta, moment in rows if meta.category in {"p2p", "family"}]
    pairs = 0
    for i, (first, t1) in enumerate(transfers):
        for second, t2 in transfers[i + 1 :]:
            if t2 - t1 > window:
                break
            if second.from_user_id == first.to_user_id and second.to_user_id == first.from_user_id:
                first.gaming = True
                second.gaming = True
                pairs += 1
                break
    tiny_burst = False
    burst_window = timedelta(hours=behaviour.gaming_window_hours)
    tiny = [(m, t) for m, t in transfers if m.from_user_id == user_id and m.amount_millimes <= behaviour.gaming_tiny_millimes]
    for index in range(len(tiny)):
        group = [m for m, t in tiny[index:] if t - tiny[index][1] <= burst_window]
        if len(group) >= 5:
            tiny_burst = True
            for meta in group:
                meta.gaming = True
            break
    session.flush()
    return pairs, tiny_burst


def compute_score(session: Session, user: User, now: datetime | None = None) -> ScoreResult:
    config = load_scoring()
    now = _aware(now) if now else datetime.now(timezone.utc)
    since = now - timedelta(days=config.window_days)
    rows = _load(session, user.id, since)
    pairs, tiny_burst = detect_gaming(session, user.id, rows, now)

    def category_of(meta: TransactionMeta) -> str:
        if meta.category == "merchant" and meta.to_user_id == user.id:
            return "sales"
        return meta.category

    qualifying = []
    family_members: set[str] = set()
    saw_family = False
    for meta, moment in rows:
        if meta.gaming or meta.amount_millimes < config.min_amount_millimes:
            continue
        category = category_of(meta)
        if category == "family":
            saw_family = True
            other = meta.to_user_id if meta.from_user_id == user.id else meta.from_user_id
            if other:
                family_members.add(other)
        elif category in SCORING_CATEGORIES:
            qualifying.append((meta, moment, category))

    counterparties: set[str] = set()
    weeks: set[tuple[int, int]] = set()
    categories: set[str] = set()
    for meta, moment, category in qualifying:
        iso = moment.isocalendar()
        weeks.add((iso[0], iso[1]))
        categories.add(category)
        if category in {"bill", "recharge"}:
            counterparties.add(f"biller:{meta.to_label}")
        elif category == "savings":
            continue
        else:
            other = meta.to_user_id if meta.from_user_id == user.id else meta.from_user_id
            if other:
                counterparties.add(other)

    values = {
        "transaction_count": len(qualifying),
        "active_weeks": len(weeks),
        "counterparties": len(counterparties),
        "family_members": len(family_members),
        "categories": len(categories),
    }
    components: list[Component] = []
    codes: list[str] = []
    total = 0.0
    for key, weight in config.weights.items():
        value_key = COMPONENT_VALUE_KEY[key]
        target = config.targets[value_key]
        value = values[value_key]
        points = round(weight * min(1.0, value / target), 1)
        state = "FULL" if value >= target else "PARTIAL" if value > 0 else "NONE"
        code = f"{key.upper()}_{state}"
        codes.append(code)
        components.append(Component(key, points, weight, value, target, code))
        total += points
    if saw_family:
        codes.append("FAMILY_TRANSFERS_ONLY_IN_FAMILY_NETWORK")
    if pairs:
        codes.append("CIRCULAR_TRANSFER_EXCLUDED")
    if tiny_burst:
        codes.append("TINY_BURST_EXCLUDED")
    bonus = 0
    from app.money_ops import premium_active

    if premium_active(user, now):
        bonus = config.premium_bonus_cap
        codes.append("PREMIUM_BONUS_CAPPED")
    final = min(config.max_score, int(round(total + bonus)))
    weakest = None
    gaps = [(c.max_points - c.points, c.key) for c in components if c.points < c.max_points]
    if gaps:
        weakest = max(gaps)[1]
    gaming = pairs >= 2 or tiny_burst
    if gaming:
        codes.append("GAMING_PATTERN")
    return ScoreResult(
        score=final,
        components=components,
        reason_codes=codes,
        gaming=gaming,
        circular_pairs=pairs,
        tiny_burst=tiny_burst,
        premium_bonus=bonus,
        weakest=weakest,
        window_days=config.window_days,
        detail=values,
    )
