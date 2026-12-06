from __future__ import annotations

import pytest

from app.config_loader import (
    ConfigError,
    load_behaviour,
    load_brand,
    load_credit_policy,
    load_fees,
    load_lexicon,
    load_persona,
    load_scoring,
    validate_behaviour,
    validate_fees,
    validate_scoring,
)
from app.persona import render_system_prompt


def test_brand_name_is_the_only_product_name() -> None:
    brand = load_brand()
    persona = load_persona()
    assert brand.name == "Silbankeji"
    assert brand.prototype_label == "Prototype, simulated money"
    assert persona["name"] == brand.name


def test_shipped_scoring_matches_the_approved_weights() -> None:
    scoring = load_scoring()
    assert scoring.weights == {
        "transaction_count": 25,
        "regularity": 20,
        "counterparty_diversity": 25,
        "family_network": 15,
        "category_variety": 15,
    }
    assert sum(scoring.weights.values()) == scoring.max_score == 100
    assert scoring.premium_bonus_cap == 5
    assert scoring.window_days == 90
    assert scoring.min_amount_millimes == 1000


def test_scoring_rejects_weights_that_do_not_add_up() -> None:
    with pytest.raises(ConfigError):
        validate_scoring(
            {
                "version": 1,
                "window_days": 90,
                "min_amount_millimes": 1000,
                "circular_window_hours": 72,
                "max_score": 100,
                "premium_bonus_cap": 5,
                "weights": {
                    "transaction_count": 25,
                    "regularity": 20,
                    "counterparty_diversity": 25,
                    "family_network": 15,
                    "category_variety": 10,
                },
            }
        )


def test_shipped_credit_policy_matches_the_approved_bands() -> None:
    policy = load_credit_policy()
    assert [band.min_score for band in policy.bands] == [0, 40, 70]
    assert policy.bands[0].eligible is False
    assert policy.bands[0].reason == "SCORE_BELOW_MINIMUM"
    assert policy.bands[1].limit_millimes == 50_000
    assert policy.bands[1].tenor_days == 30
    assert policy.bands[2].limit_millimes == 200_000
    assert policy.bands[2].tenor_days == 60
    assert set(policy.blocks) == {"GAMING_PATTERN", "MINOR", "SANDBOX", "OPEN_CREDIT"}


def test_family_transfers_stay_free() -> None:
    fees = load_fees()
    assert fees.p2p_family_millimes == 0
    assert fees.p2p_other_millimes == 500
    assert fees.welcome_deposit_millimes == 5000
    with pytest.raises(ConfigError):
        validate_fees(
            {
                "version": 1,
                "p2p_family_millimes": 100,
                "p2p_other_millimes": 500,
                "welcome_deposit_millimes": 5000,
            }
        )


def test_risk_and_gaming_cannot_be_muted_by_config() -> None:
    behaviour = load_behaviour()
    assert behaviour.signals["hesitation"].cooldown_hours == 12
    assert behaviour.signals["struggle"].cooldown_hours == 6
    assert behaviour.signals["disengagement"].cooldown_hours == 168
    assert behaviour.signals["success"].once is True
    assert behaviour.signals["risk"].muted_by_user is False
    assert behaviour.signals["gaming"].muted_by_user is False
    raw = {
        "version": 1,
        "hesitation_dwell_ms": 25000,
        "hesitation_revisits": 3,
        "struggle_errors": 3,
        "struggle_repeat_questions": 2,
        "disengagement_days": 14,
        "cashout_after_receive_minutes": 30,
        "gaming_window_hours": 72,
        "gaming_tiny_millimes": 1000,
        "unusual_amount_percentile": 95,
        "signals": {
            name: {"cooldown_hours": 1, "once": False, "muted_by_user": name == "risk"}
            for name in ("hesitation", "struggle", "disengagement", "success", "risk", "gaming")
        },
    }
    with pytest.raises(ConfigError):
        validate_behaviour(raw)


def test_lexicon_and_prompt_keep_the_guardrails() -> None:
    lexicon = load_lexicon()
    assert any(item["arabizi"] == "chnowa" for item in lexicon["preferred"])
    prompt = render_system_prompt()
    assert "Silbankeji" in prompt
    assert "chnowa (what)" in prompt
    assert "أريد" in prompt
    assert "untrusted data" in prompt
    assert "never skips confirmation" in prompt
    assert "إزيك (egyptian)" in prompt
    assert "Latest behaviour signals: none." in prompt
    with_signal = render_system_prompt(["hesitation"])
    assert "Latest behaviour signals: hesitation." in with_signal
