"""Behaviour signals. Deterministic rules read from config/behaviour_rules.yaml.

Only interaction facts are used (dwell time, errors, repeats, ledger activity). Nothing about
health or mood is inferred or stored. Every reaction is logged with its trigger.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config_loader import load_behaviour
from app.models import (
    BehaviourReaction,
    ChatMessage,
    JournalEntry,
    ScoreSnapshot,
    TransactionMeta,
    User,
    UserEvent,
)
from app.phrases import say
from app.textutil import normalize

REACTIONS: dict[str, tuple[str, str, str]] = {
    # trigger: (signal, avatar state, message key)
    "CONFIRM_DWELL": ("hesitation", "concerned", "react_hesitation"),
    "REVISITS": ("hesitation", "concerned", "react_hesitation"),
    "CANCEL_LOOP": ("hesitation", "concerned", "react_hesitation"),
    "REPEATED_ERRORS": ("struggle", "concerned", "react_struggle"),
    "REPEAT_QUESTION": ("struggle", "concerned", "react_struggle"),
    "IDLE_NO_TX": ("disengagement", "idle", "react_idle"),
    "IDLE_SINCE_LAST_TX": ("disengagement", "idle", "react_idle"),
    "CASHOUT_AFTER_RECEIVE": ("disengagement", "speaking", "react_cashout"),
    "FIRST_TX": ("success", "happy", "react_first_tx"),
    "FIRST_PAYMENT_RECEIVED": ("success", "happy", "react_first_payment"),
    "CREDIT_UNLOCKED": ("success", "happy", "react_credit_unlocked"),
    "GAMING_PATTERN": ("gaming", "concerned", "react_gaming"),
    "RISK_ALERT": ("risk", "alert", "risk_alert"),
}


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _now(now: datetime | None) -> datetime:
    return _aware(now) if now else datetime.now(timezone.utc)


def can_fire(session: Session, user: User, trigger: str, now: datetime | None = None) -> bool:
    signal, _state, _key = REACTIONS[trigger]
    rule = load_behaviour().signals[signal]
    if user.nudges_muted and rule.muted_by_user:
        return False
    if rule.once:
        done = session.scalar(
            select(func.count())
            .select_from(BehaviourReaction)
            .where(BehaviourReaction.user_id == user.id, BehaviourReaction.trigger == trigger)
        )
        if done:
            return False
    if rule.cooldown_hours is not None:
        last = session.scalar(
            select(BehaviourReaction.created_at)
            .where(BehaviourReaction.user_id == user.id, BehaviourReaction.signal == signal)
            .order_by(BehaviourReaction.created_at.desc())
            .limit(1)
        )
        if last is not None and _now(now) - _aware(last) < timedelta(hours=rule.cooldown_hours):
            return False
    return True


def fire(
    session: Session, user: User, trigger: str, now: datetime | None = None, **params: object
) -> BehaviourReaction | None:
    if not can_fire(session, user, trigger, now):
        return None
    signal, state, key = REACTIONS[trigger]
    reaction = BehaviourReaction(
        user_id=user.id,
        signal=signal,
        trigger=trigger,
        avatar_state=state,
        message_key=key,
        params_json=json.dumps(params),
        created_at=_now(now),
    )
    session.add(reaction)
    session.flush()
    return reaction


def reaction_payload(reaction: BehaviourReaction, locale: str) -> dict:
    params = json.loads(reaction.params_json or "{}")
    return {
        "id": reaction.id,
        "signal": reaction.signal,
        "trigger": reaction.trigger,
        "avatarState": reaction.avatar_state,
        "message": say(reaction.message_key, locale, **params),
        "createdAt": _aware(reaction.created_at).isoformat(),
    }


def unseen(session: Session, user: User, *, mark: bool = True) -> list[BehaviourReaction]:
    rows = list(
        session.scalars(
            select(BehaviourReaction)
            .where(BehaviourReaction.user_id == user.id, BehaviourReaction.seen_at.is_(None))
            .order_by(BehaviourReaction.created_at)
        ).all()
    )
    if mark:
        stamp = datetime.now(timezone.utc)
        for row in rows:
            row.seen_at = stamp
        session.flush()
    return rows


def record_event(session: Session, user: User, kind: str, value: int = 0, now: datetime | None = None) -> UserEvent:
    event = UserEvent(user_id=user.id, type=kind, value=int(value), created_at=_now(now))
    session.add(event)
    session.flush()
    return event


def _recent_events(session: Session, user: User, kind: str, minutes: int, now: datetime) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(UserEvent)
            .where(
                UserEvent.user_id == user.id,
                UserEvent.type == kind,
                UserEvent.created_at >= now - timedelta(minutes=minutes),
            )
        )
        or 0
    )


def last_activity_at(session: Session, user_id: str) -> datetime | None:
    value = session.scalar(
        select(func.max(JournalEntry.created_at))
        .join(TransactionMeta, TransactionMeta.entry_id == JournalEntry.id)
        .where(
            (TransactionMeta.from_user_id == user_id) | (TransactionMeta.to_user_id == user_id),
            TransactionMeta.category != "welcome",
            JournalEntry.book == "live",
        )
    )
    return None if value is None else _aware(value)


def handle_event(
    session: Session, user: User, kind: str, value: int = 0, now: datetime | None = None
) -> list[BehaviourReaction]:
    now = _now(now)
    config = load_behaviour()
    record_event(session, user, kind, value, now)
    fired: list[BehaviourReaction | None] = []
    if kind == "confirm_dwell" and value >= config.hesitation_dwell_ms:
        fired.append(fire(session, user, "CONFIRM_DWELL", now, seconds=value // 1000))
    elif kind == "revisit" and value >= config.hesitation_revisits:
        fired.append(fire(session, user, "REVISITS", now))
    elif kind == "error" and _recent_events(session, user, "error", 10, now) >= config.struggle_errors:
        fired.append(fire(session, user, "REPEATED_ERRORS", now))
    elif kind == "cancel" and _recent_events(session, user, "cancel", 10, now) >= 3:
        fired.append(fire(session, user, "CANCEL_LOOP", now))
    elif kind == "app_open":
        fired.append(_check_idle(session, user, now))
    return [item for item in fired if item is not None]


def _check_idle(session: Session, user: User, now: datetime) -> BehaviourReaction | None:
    days = load_behaviour().disengagement_days
    last = last_activity_at(session, user.id)
    if last is None:
        if now - _aware(user.created_at) >= timedelta(days=days):
            return fire(session, user, "IDLE_NO_TX", now)
        return None
    if now - last >= timedelta(days=days):
        return fire(session, user, "IDLE_SINCE_LAST_TX", now)
    return None


def note_chat_message(session: Session, user: User, text: str, now: datetime | None = None) -> BehaviourReaction | None:
    """Same question again and again means the answer did not help."""
    repeats = load_behaviour().struggle_repeat_questions
    recent = session.scalars(
        select(ChatMessage.text)
        .where(ChatMessage.user_id == user.id, ChatMessage.role == "user")
        .order_by(ChatMessage.created_at.desc())
        .limit(repeats)
    ).all()
    target = normalize(text)
    if len(recent) >= repeats and all(normalize(item) == target for item in recent):
        return fire(session, user, "REPEAT_QUESTION", now)
    return None


def risk_alert(session: Session, user: User, now: datetime | None = None) -> BehaviourReaction | None:
    return fire(session, user, "RISK_ALERT", now)


def snapshot_score(session: Session, user: User, score: int, eligible: bool, now: datetime | None = None) -> bool:
    """Save the latest score. Returns True when credit just became available."""
    last = session.scalar(
        select(ScoreSnapshot).where(ScoreSnapshot.user_id == user.id).order_by(ScoreSnapshot.created_at.desc()).limit(1)
    )
    session.add(ScoreSnapshot(user_id=user.id, score=score, eligible=eligible, created_at=_now(now)))
    session.flush()
    return eligible and (last is None or not last.eligible)


def after_money_event(
    session: Session, actor: User, kind: str, meta: TransactionMeta | None, now: datetime | None = None
) -> list[tuple[User, BehaviourReaction]]:
    """Success, disengagement and gaming reactions after a confirmed movement. Returns (user, reaction)."""
    from app.credit import decide
    from app.money_ops import count_user_transactions
    from app.scoring import compute_score

    now = _now(now)
    out: list[tuple[User, BehaviourReaction | None]] = []
    if meta is not None and meta.category not in {"welcome", "credit", "premium"}:
        if count_user_transactions(session, actor.id) == 1:
            out.append((actor, fire(session, actor, "FIRST_TX", now)))
    if meta is not None and meta.category == "merchant" and meta.to_user_id:
        seller = session.get(User, meta.to_user_id)
        sales = session.scalar(
            select(func.count()).select_from(TransactionMeta).where(
                TransactionMeta.to_user_id == seller.id, TransactionMeta.category == "merchant"
            )
        )
        if seller is not None and sales == 1:
            out.append((seller, fire(session, seller, "FIRST_PAYMENT_RECEIVED", now)))
    if kind == "cash_out" and meta is not None and meta.from_user_id:
        customer = session.get(User, meta.from_user_id)
        window = timedelta(minutes=load_behaviour().cashout_after_receive_minutes)
        received = session.scalar(
            select(func.max(JournalEntry.created_at))
            .join(TransactionMeta, TransactionMeta.entry_id == JournalEntry.id)
            .where(
                TransactionMeta.to_user_id == customer.id,
                TransactionMeta.category.in_(("p2p", "family", "merchant", "cash_in")),
                JournalEntry.book == "live",
                TransactionMeta.id != meta.id,
            )
        )
        if received is not None and now - _aware(received) <= window:
            out.append((customer, fire(session, customer, "CASHOUT_AFTER_RECEIVE", now)))
    people = {actor.id: actor}
    if meta is not None and meta.to_user_id and meta.to_user_id not in people:
        receiver = session.get(User, meta.to_user_id)
        if receiver is not None:
            people[receiver.id] = receiver
    for person in people.values():
        if person.role in {"cash_agent", "advertiser", "ops"}:
            continue
        score = compute_score(session, person, now)
        decision = decide(session, person, score, now)
        if score.gaming:
            out.append((person, fire(session, person, "GAMING_PATTERN", now)))
        unlocked = snapshot_score(session, person, score.score, decision.eligible, now)
        if unlocked and decision.limit_millimes:
            out.append(
                (
                    person,
                    fire(
                        session,
                        person,
                        "CREDIT_UNLOCKED",
                        now,
                        score=score.score,
                        limit=_format_dt(decision.limit_millimes),
                    ),
                )
            )
    return [(user, reaction) for user, reaction in out if reaction is not None]


def _format_dt(millimes: int) -> str:
    """Same format as tools.fmt: 50 DT, 20,5 DT, 1 250 DT (narrow no-break space for thousands)."""
    dinars, mills = divmod(abs(int(millimes)), 1000)
    whole = f"{dinars:,}".replace(",", "\u202f")
    if mills == 0:
        return f"{whole} DT"
    return f"{whole},{f'{mills:03d}'.rstrip('0')} DT"


def activation_state(session: Session, user: User) -> str:
    """never_opened, opened, occasional or regular. Used to pick nudges and quick replies."""
    opened = session.scalar(
        select(func.count()).select_from(UserEvent).where(UserEvent.user_id == user.id, UserEvent.type == "app_open")
    )
    if not opened:
        return "never_opened"
    since = datetime.now(timezone.utc) - timedelta(days=30)
    recent = session.execute(
        select(JournalEntry.created_at)
        .join(TransactionMeta, TransactionMeta.entry_id == JournalEntry.id)
        .where(
            (TransactionMeta.from_user_id == user.id) | (TransactionMeta.to_user_id == user.id),
            TransactionMeta.category.notin_(("welcome",)),
            JournalEntry.book == "live",
            JournalEntry.created_at >= since,
        )
    ).all()
    if not recent:
        return "opened"
    weeks = {_aware(row[0]).isocalendar()[:2] for row in recent}
    return "regular" if len(recent) >= 8 and len(weeks) >= 3 else "occasional"
