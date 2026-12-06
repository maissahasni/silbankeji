from __future__ import annotations

import random
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config_loader import CONFIG_DIR, ConfigError, _read_yaml
from app.models import QuizAttempt, User


@lru_cache(maxsize=1)
def load_quiz() -> dict:
    data = _read_yaml(CONFIG_DIR / "scam_quiz.yaml")
    scenarios = data.get("scenarios") or []
    if len(scenarios) < 3:
        raise ConfigError("The scam quiz needs at least three scenarios.")
    for item in scenarios:
        if item.get("answer") not in {"real", "scam"}:
            raise ConfigError(f"Quiz scenario {item.get('id')} needs answer real or scam.")
        for key in ("prompt", "why"):
            if not item.get(key, {}).get("arabizi") or not item.get(key, {}).get("ar"):
                raise ConfigError(f"Quiz scenario {item.get('id')} needs both scripts for {key}.")
    return data


def scenario_by_id(scenario_id: str) -> dict | None:
    return next((s for s in load_quiz()["scenarios"] if s["id"] == scenario_id), None)


def next_scenario(session: Session, user: User, rng: random.Random | None = None) -> dict | None:
    done = set(
        session.scalars(
            select(QuizAttempt.scenario_id).where(QuizAttempt.user_id == user.id, QuizAttempt.correct.is_(True))
        ).all()
    )
    pool = [s for s in load_quiz()["scenarios"] if s["id"] not in done]
    if not pool:
        return None
    return (rng or random).choice(pool)


def score_so_far(session: Session, user: User) -> tuple[int, int]:
    total = len(load_quiz()["scenarios"])
    right = len(
        set(
            session.scalars(
                select(QuizAttempt.scenario_id).where(QuizAttempt.user_id == user.id, QuizAttempt.correct.is_(True))
            ).all()
        )
    )
    return right, total


def localized(item: dict, key: str, locale: str) -> str:
    return item[key]["ar" if locale == "ar" else "arabizi"]
