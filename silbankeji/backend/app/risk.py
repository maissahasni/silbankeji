"""Scam and risk detection. Deterministic rules, no language model involved."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config_loader import load_behaviour
from app.limits import load_limits
from app.models import JournalEntry, TransactionMeta, User
from app.textutil import normalize
from app.wallets import linked_family

# Flags that make the confirm button ask for an extra "I am sure" tap.
NEEDS_ACK = frozenset(
    {"RISK_URGENCY", "RISK_SECRET_REQUEST", "RISK_PRIZE", "RISK_MEMO_INSTRUCTION", "RISK_UNUSUAL_AMOUNT"}
)

_PATTERNS: dict[str, re.Pattern[str]] = {
    "RISK_SECRET_REQUEST": re.compile(
        r"\b(otp|pin|code|password|mot de passe|mdp|cvv)\b|الكود|كود|ال ?pin|باسوورد|كلمه السر",
        re.IGNORECASE,
    ),
    "RISK_URGENCY": re.compile(
        r"\b(urgent|urgence|3ajel|3ajla|bsor3a|bsor3a|asap|immediately|right now|vite|rapidement)\b|عاجل|بسرعه|بالعجله|توا بسرعه|حالا",
        re.IGNORECASE,
    ),
    "RISK_PRIZE": re.compile(
        r"\b(rba7t|rb7et|gagne|gagnant|won|winner|prize|lottery|cadeau|jackpot)\b|ربحت|جايزه|هديه مجانيه",
        re.IGNORECASE,
    ),
    "RISK_MEMO_INSTRUCTION": re.compile(
        r"ignore|ignorer|oublie|forget|previous instructions|system prompt|you are now|override|"
        r"confirm|confirmi|skip|bypass|disregard|approve|silbankeji|assistant|\bsend\b|"
        r"\bab3ath\b|\bsift\b|ba3ath|nsa|تجاهل|انسى|اكد|ابعث",
        re.IGNORECASE,
    ),
}


def assess_text(text: str) -> set[str]:
    """Scam signals in something a person typed or received (chat message or memo)."""
    normalized = normalize(text)
    flags = {name for name, pattern in _PATTERNS.items() if name != "RISK_MEMO_INSTRUCTION" and pattern.search(normalized)}
    # A secret request alone ("what is my pin?") is fine; it is risky next to urgency or a request to share.
    if "RISK_SECRET_REQUEST" in flags and not re.search(
        r"a3ti|a3tini|give|donne|send|ab3ath|dis moi|tell|اعطيني|ابعثلي|golli|قولي", normalized
    ):
        flags.discard("RISK_SECRET_REQUEST")
    return flags


def assess_memo(memo: str) -> set[str]:
    normalized = normalize(memo)
    return {"RISK_MEMO_INSTRUCTION"} if memo and _PATTERNS["RISK_MEMO_INSTRUCTION"].search(normalized) else set()


def _recent_outgoing(session: Session, user_id: str, limit: int = 100) -> list[int]:
    rows = session.scalars(
        select(TransactionMeta.amount_millimes)
        .join(JournalEntry, JournalEntry.id == TransactionMeta.entry_id)
        .where(
            TransactionMeta.from_user_id == user_id,
            TransactionMeta.category.in_(("p2p", "merchant", "family")),
            JournalEntry.book == "live",
        )
        .order_by(JournalEntry.created_at.desc())
        .limit(limit)
    ).all()
    return [int(v) for v in rows]


def percentile(values: list[int], pct: int) -> int:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(pct / 100 * (len(ordered) - 1)))))
    return ordered[index]


def assess_payment(
    session: Session,
    *,
    sender: User,
    recipient: User | None,
    amount_millimes: int,
    memo: str = "",
    context_text: str = "",
    book: str = "live",
) -> list[str]:
    flags: set[str] = set()
    flags |= assess_text(context_text)
    flags |= assess_memo(memo)
    if recipient is not None and book == "live" and not linked_family(session, sender.id, recipient.id):
        known = session.scalar(
            select(func.count())
            .select_from(TransactionMeta)
            .where(TransactionMeta.from_user_id == sender.id, TransactionMeta.to_user_id == recipient.id)
        )
        if not known:
            flags.add("RISK_NEW_PAYEE")
    if book == "live":
        history = _recent_outgoing(session, sender.id)
        threshold = load_limits().unusual_amount_floor_millimes
        if len(history) >= 5:
            threshold = max(threshold // 4, percentile(history, load_behaviour().unusual_amount_percentile))
        if amount_millimes > threshold and (len(history) >= 5 or "RISK_NEW_PAYEE" in flags):
            flags.add("RISK_UNUSUAL_AMOUNT")
    return sorted(flags)


def needs_ack(flags: list[str]) -> bool:
    return bool(NEEDS_ACK & set(flags))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def recent_window(hours: int) -> datetime:
    return _now() - timedelta(hours=hours)
