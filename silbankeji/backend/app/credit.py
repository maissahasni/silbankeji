"""Credit policy. Deterministic: the language model can explain a decision but never change it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_credit_policy
from app.models import User
from app.money_ops import open_loan
from app.scoring import ScoreResult, compute_score


@dataclass
class CreditDecision:
    eligible: bool
    score: int
    limit_millimes: int | None
    tenor_days: int | None
    reason_codes: list[str]
    blocks: list[str] = field(default_factory=list)
    need_score: int | None = None


def decide(session: Session, user: User, score: ScoreResult | None = None, now: datetime | None = None) -> CreditDecision:
    policy = load_credit_policy()
    score = score or compute_score(session, user, now)
    eligible_floor = min((band.min_score for band in policy.bands if band.eligible), default=None)
    blocks: list[str] = []
    if user.sandbox_mode:
        blocks.append("SANDBOX")
    if user.is_minor:
        blocks.append("MINOR")
    if open_loan(session, user.id) is not None:
        blocks.append("OPEN_CREDIT")
    if score.gaming:
        blocks.append("GAMING_PATTERN")
    if blocks:
        return CreditDecision(False, score.score, None, None, list(blocks), blocks, eligible_floor)
    band = max((b for b in policy.bands if b.min_score <= score.score), key=lambda b: b.min_score)
    if not band.eligible:
        return CreditDecision(False, score.score, None, None, [band.reason or "SCORE_BELOW_MINIMUM"], [], eligible_floor)
    return CreditDecision(
        True,
        score.score,
        band.limit_millimes,
        band.tenor_days,
        [f"SCORE_BAND_{band.min_score}"],
        [],
        eligible_floor,
    )
