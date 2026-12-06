from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config_loader import CONFIG_DIR, ConfigError, _read_yaml
from app.ledger import LedgerError
from app.models import JournalEntry, TransactionMeta, User

OUTFLOW_CATEGORIES = ("p2p", "family", "merchant", "bill", "recharge", "cash_out", "premium")


@dataclass(frozen=True)
class Limits:
    per_transaction_millimes: int
    daily_millimes: int


@dataclass(frozen=True)
class LimitsConfig:
    adult: Limits
    minor: Limits
    unusual_amount_floor_millimes: int


@lru_cache(maxsize=1)
def load_limits() -> LimitsConfig:
    data = _read_yaml(CONFIG_DIR / "limits.yaml")

    def block(name: str) -> Limits:
        raw = data.get(name) or {}
        per, daily = raw.get("per_transaction_millimes"), raw.get("daily_millimes")
        if not isinstance(per, int) or not isinstance(daily, int) or per <= 0 or daily < per:
            raise ConfigError(f"Limits for {name} are invalid.")
        return Limits(per, daily)

    floor = data.get("unusual_amount_floor_millimes")
    if not isinstance(floor, int) or floor <= 0:
        raise ConfigError("unusual_amount_floor_millimes must be positive.")
    return LimitsConfig(block("adult"), block("minor"), floor)


def limits_for(user: User) -> Limits:
    config = load_limits()
    return config.minor if user.is_minor else config.adult


def outflow_since(session: Session, user_id: str, since: datetime) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(TransactionMeta.amount_millimes), 0))
        .join(JournalEntry, JournalEntry.id == TransactionMeta.entry_id)
        .where(
            TransactionMeta.from_user_id == user_id,
            TransactionMeta.category.in_(OUTFLOW_CATEGORIES),
            JournalEntry.book == "live",
            JournalEntry.created_at >= since,
        )
    )
    return int(total or 0)


def check_limits(session: Session, user: User, amount_millimes: int, book: str, now: datetime | None = None) -> None:
    if book == "sandbox":
        return
    limits = limits_for(user)
    if amount_millimes > limits.per_transaction_millimes:
        raise LedgerError("LIMIT_PER_TRANSACTION", f"limit:{limits.per_transaction_millimes}")
    since = (now or datetime.now(timezone.utc)) - timedelta(hours=24)
    if outflow_since(session, user.id, since) + amount_millimes > limits.daily_millimes:
        raise LedgerError("LIMIT_DAILY", f"limit:{limits.daily_millimes}")
