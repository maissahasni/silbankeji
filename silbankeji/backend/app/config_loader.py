from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.settings import REPO_ROOT

CONFIG_DIR = REPO_ROOT / "config"
BRAND_PATH = REPO_ROOT / "shared" / "brand.json"

REQUIRED_SAFETY_BLOCKS = frozenset({"GAMING_PATTERN", "MINOR", "SANDBOX", "OPEN_CREDIT"})
REQUIRED_SIGNALS = frozenset(
    {"hesitation", "struggle", "disengagement", "success", "risk", "gaming"}
)
SCORE_TARGET_DEFAULTS = {
    "transaction_count": 20,
    "active_weeks": 8,
    "counterparties": 8,
    "family_members": 3,
    "categories": 5,
}
SCORE_WEIGHT_KEYS = (
    "transaction_count",
    "regularity",
    "counterparty_diversity",
    "family_network",
    "category_variety",
)
AVATAR_STATES = ("idle", "listening", "thinking", "speaking", "happy", "concerned", "alert")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Brand:
    name: str
    prototype_label: str
    locale_default: str


@dataclass(frozen=True)
class ScoringConfig:
    version: int
    window_days: int
    min_amount_millimes: int
    circular_window_hours: int
    max_score: int
    premium_bonus_cap: int
    weights: dict[str, int]
    targets: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class CreditBand:
    min_score: int
    eligible: bool
    reason: str | None
    limit_millimes: int | None
    tenor_days: int | None


@dataclass(frozen=True)
class CreditPolicyConfig:
    version: int
    bands: tuple[CreditBand, ...]
    blocks: tuple[str, ...]


@dataclass(frozen=True)
class FeesConfig:
    version: int
    p2p_family_millimes: int
    p2p_other_millimes: int
    welcome_deposit_millimes: int
    premium_monthly_millimes: int = 3000
    premium_yearly_millimes: int = 30000


@dataclass(frozen=True)
class SignalRule:
    cooldown_hours: int | None
    once: bool
    muted_by_user: bool


@dataclass(frozen=True)
class BehaviourConfig:
    version: int
    hesitation_dwell_ms: int
    hesitation_revisits: int
    struggle_errors: int
    struggle_repeat_questions: int
    disengagement_days: int
    cashout_after_receive_minutes: int
    gaming_window_hours: int
    gaming_tiny_millimes: int
    unusual_amount_percentile: int
    signals: dict[str, SignalRule]


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} must be a mapping.")
    return data


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"{label} must be a non-negative integer.")
    return value


def load_brand() -> Brand:
    with BRAND_PATH.open(encoding="utf-8") as handle:
        raw = json.load(handle)
    name = raw.get("name")
    label = raw.get("prototypeLabel")
    locale = raw.get("localeDefault")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError("Brand name is missing.")
    if not isinstance(label, str) or not label.strip():
        raise ConfigError("Prototype label is missing.")
    if locale not in {"arabizi", "ar"}:
        raise ConfigError("localeDefault must be arabizi or ar.")
    return Brand(name=name.strip(), prototype_label=label.strip(), locale_default=locale)


def load_persona() -> dict:
    data = _read_yaml(CONFIG_DIR / "persona.yaml")
    states = data.get("avatar_states")
    if tuple(states or []) != AVATAR_STATES:
        raise ConfigError("Avatar states must stay idle, listening, thinking, speaking, happy, concerned, alert.")
    if not data.get("guardrail") or not data.get("memo_rule"):
        raise ConfigError("Persona guardrail and memo rule are required.")
    data.pop("name", None)
    data["name"] = load_brand().name
    return data


def load_lexicon() -> dict:
    data = _read_yaml(CONFIG_DIR / "lexicon.yaml")
    preferred = data.get("preferred") or []
    if not preferred:
        raise ConfigError("Lexicon needs preferred words.")
    for entry in preferred:
        if not all(entry.get(key) for key in ("arabizi", "arabic", "gloss")):
            raise ConfigError("Each preferred word needs arabizi, arabic, and gloss.")
    banned = _banned_words(data)
    if not banned:
        raise ConfigError("Lexicon needs banned words.")
    for example in data.get("examples") or []:
        for word in banned:
            if word and word in example:
                raise ConfigError(f"Lexicon example contains a banned word: {word}")
    return data


def _banned_words(lexicon: dict) -> list[str]:
    words = [item for item in lexicon.get("banned_msa") or [] if isinstance(item, str)]
    for item in lexicon.get("banned_other_dialect") or []:
        if isinstance(item, dict) and item.get("word"):
            words.append(item["word"])
    return words


def validate_scoring(data: dict) -> ScoringConfig:
    weights = data.get("weights")
    if not isinstance(weights, dict) or set(weights) != set(SCORE_WEIGHT_KEYS):
        raise ConfigError("Score weights must be exactly the five approved components.")
    parsed = {key: _positive_int(weights.get(key), key) for key in SCORE_WEIGHT_KEYS}
    if any(value <= 0 for value in parsed.values()):
        raise ConfigError("Each score weight must be positive.")
    max_score = _positive_int(data.get("max_score"), "max_score")
    if sum(parsed.values()) != max_score:
        raise ConfigError("Score weights must add up to max_score.")
    return ScoringConfig(
        version=_positive_int(data.get("version"), "version"),
        window_days=_positive_int(data.get("window_days"), "window_days"),
        min_amount_millimes=_positive_int(data.get("min_amount_millimes"), "min_amount_millimes"),
        circular_window_hours=_positive_int(data.get("circular_window_hours"), "circular_window_hours"),
        max_score=max_score,
        premium_bonus_cap=_positive_int(data.get("premium_bonus_cap"), "premium_bonus_cap"),
        weights=parsed,
        targets=_score_targets(data.get("targets")),
    )


def _score_targets(raw: object) -> dict[str, int]:
    targets = dict(SCORE_TARGET_DEFAULTS)
    if raw is None:
        return targets
    if not isinstance(raw, dict) or set(raw) - set(SCORE_TARGET_DEFAULTS):
        raise ConfigError("Score targets must use the approved keys.")
    for key, value in raw.items():
        parsed = _positive_int(value, f"targets.{key}")
        if parsed <= 0:
            raise ConfigError("Each score target must be positive.")
        targets[key] = parsed
    return targets


def load_scoring() -> ScoringConfig:
    return validate_scoring(_read_yaml(CONFIG_DIR / "scoring.yaml"))


def validate_credit_policy(data: dict) -> CreditPolicyConfig:
    blocks = tuple(data.get("blocks") or [])
    missing = REQUIRED_SAFETY_BLOCKS - set(blocks)
    if missing:
        raise ConfigError(f"Credit policy is missing safety blocks: {', '.join(sorted(missing))}.")
    bands: list[CreditBand] = []
    for band in data.get("bands") or []:
        eligible = band.get("eligible")
        if not isinstance(eligible, bool):
            raise ConfigError("Each credit band needs an eligible flag.")
        limit = band.get("limit_millimes")
        tenor = band.get("tenor_days")
        if eligible and (not isinstance(limit, int) or not isinstance(tenor, int)):
            raise ConfigError("An eligible credit band needs a limit and a tenor.")
        bands.append(
            CreditBand(
                min_score=_positive_int(band.get("min_score"), "min_score"),
                eligible=eligible,
                reason=band.get("reason"),
                limit_millimes=limit if isinstance(limit, int) else None,
                tenor_days=tenor if isinstance(tenor, int) else None,
            )
        )
    if not bands:
        raise ConfigError("Credit policy needs bands.")
    return CreditPolicyConfig(
        version=_positive_int(data.get("version"), "version"),
        bands=tuple(bands),
        blocks=blocks,
    )


def load_credit_policy() -> CreditPolicyConfig:
    return validate_credit_policy(_read_yaml(CONFIG_DIR / "credit_policy.yaml"))


def validate_fees(data: dict) -> FeesConfig:
    family = data.get("p2p_family_millimes")
    if family != 0:
        raise ConfigError("Linked family transfers stay free.")
    return FeesConfig(
        version=_positive_int(data.get("version"), "version"),
        p2p_family_millimes=0,
        p2p_other_millimes=_positive_int(data.get("p2p_other_millimes"), "p2p_other_millimes"),
        welcome_deposit_millimes=_positive_int(data.get("welcome_deposit_millimes"), "welcome_deposit_millimes"),
        premium_monthly_millimes=_positive_int(data.get("premium_monthly_millimes", 3000), "premium_monthly_millimes"),
        premium_yearly_millimes=_positive_int(data.get("premium_yearly_millimes", 30000), "premium_yearly_millimes"),
    )


def load_fees() -> FeesConfig:
    return validate_fees(_read_yaml(CONFIG_DIR / "fees.yaml"))


def validate_behaviour(data: dict) -> BehaviourConfig:
    raw_signals = data.get("signals")
    if not isinstance(raw_signals, dict) or set(raw_signals) != REQUIRED_SIGNALS:
        raise ConfigError("Behaviour rules need exactly the six approved signals.")
    signals: dict[str, SignalRule] = {}
    for name, rule in raw_signals.items():
        muted = rule.get("muted_by_user")
        if not isinstance(muted, bool) or not isinstance(rule.get("once"), bool):
            raise ConfigError(f"Signal {name} needs once and muted_by_user flags.")
        cooldown = rule.get("cooldown_hours")
        if cooldown is not None and (isinstance(cooldown, bool) or not isinstance(cooldown, int) or cooldown < 0):
            raise ConfigError(f"Signal {name} has a bad cooldown.")
        signals[name] = SignalRule(cooldown_hours=cooldown, once=rule["once"], muted_by_user=muted)
    if signals["risk"].muted_by_user or signals["gaming"].muted_by_user:
        raise ConfigError("Risk warnings and gaming score rules stay on when nudges are muted.")
    return BehaviourConfig(
        version=_positive_int(data.get("version"), "version"),
        hesitation_dwell_ms=_positive_int(data.get("hesitation_dwell_ms"), "hesitation_dwell_ms"),
        hesitation_revisits=_positive_int(data.get("hesitation_revisits"), "hesitation_revisits"),
        struggle_errors=_positive_int(data.get("struggle_errors"), "struggle_errors"),
        struggle_repeat_questions=_positive_int(data.get("struggle_repeat_questions"), "struggle_repeat_questions"),
        disengagement_days=_positive_int(data.get("disengagement_days"), "disengagement_days"),
        cashout_after_receive_minutes=_positive_int(
            data.get("cashout_after_receive_minutes"), "cashout_after_receive_minutes"
        ),
        gaming_window_hours=_positive_int(data.get("gaming_window_hours"), "gaming_window_hours"),
        gaming_tiny_millimes=_positive_int(data.get("gaming_tiny_millimes"), "gaming_tiny_millimes"),
        unusual_amount_percentile=_positive_int(data.get("unusual_amount_percentile"), "unusual_amount_percentile"),
        signals=signals,
    )


def load_behaviour() -> BehaviourConfig:
    return validate_behaviour(_read_yaml(CONFIG_DIR / "behaviour_rules.yaml"))


def validate_all() -> None:
    load_brand()
    load_persona()
    load_lexicon()
    load_scoring()
    load_credit_policy()
    load_fees()
    load_behaviour()
