from __future__ import annotations

import re

import pytest
from sqlalchemy import select

from app.agent import Agent
from app.models import User
from app.nlu import parse
from app.settings import Settings
from app.speech import speechify, transliterate
from tests.test_agent_units import session, who  # noqa: F401  (fixtures reused)


@pytest.mark.parametrize(
    "text,intent",
    [
        ("3andi kadech", "balance"),
        ("kadech 3andi", "balance"),
        ("chna7welek", "how_are_you"),
        ("chkoun enti", "who_are_you"),
        ("enti hmar", "insult"),
        ("kifech nekhdem", "help"),
        ("wafferli 10 dinar fel hadaf", "savings_deposit"),
        ("ilgha", "cancel_text"),
        ("ab3ath -5 dinar l Hedi", "bad_amount"),
    ],
)
def test_new_intents(text, intent):
    assert parse(text).name == intent


def test_twenty_d_is_twenty_dinars():
    assert parse("ab3ath 20d l Hedi").amount == 20_000


def test_negative_amount_is_refused_not_flipped(session):  # noqa: F811
    fatma = who(session, "Fatma")
    reply = Agent(Settings(anthropic_api_key="")).reply(session, fatma, "ab3ath -5 dinar l Hedi")
    assert not reply.proposals


def test_speech_is_arabic_script_with_tunisian_amounts():
    spoken = speechify("Tawa 3andek 215,7 DT.")
    assert "215 دينار و700 مليم" in spoken
    assert not re.search(r"[A-Za-z]", speechify("توّا عندك 215,7 DT."))


def test_names_and_brands_are_transliterated():
    assert transliterate("Confirmi") == "كونفيرمي"
    assert not re.search(r"[A-Za-z]", speechify("خلاص STEG بـ45,000 DT"))


def test_voice_reply_carries_speech_and_slip_names_amount(session):  # noqa: F811
    fatma = who(session, "Fatma")
    agent = Agent(Settings(anthropic_api_key=""))
    balance = agent.reply(session, fatma, "9addech 3andi")
    assert "215 دينار و700 مليم" in balance.speech
    slip = agent.reply(session, fatma, "ab3ath 20 dinar l Hedi")
    assert slip.proposals
    assert "تحويل 20 دينار لهادي" in slip.speech
    assert "والمعلوم 500 مليم" in slip.speech
    assert not re.search(r"[A-Za-z]", slip.speech)


def test_summary_is_a_rolling_thirty_days_not_the_calendar_month(session):  # noqa: F811
    from datetime import datetime, timedelta, timezone

    from app import accounting

    now = datetime.now(timezone.utc)
    out = accounting.summary(session, who(session, "Fatma"), "live", now=now)
    assert out["monthStart"] == (now - timedelta(days=29)).date().isoformat()
    assert out["incomeMillimes"] > 0 and out["spentMillimes"] > 0
