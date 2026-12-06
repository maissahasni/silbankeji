from app.behaviour import _format_dt
from app.tools import fmt


def test_reaction_amounts_use_the_same_short_format_as_the_agent():
    for millimes in (0, 20_000, 20_500, 50_000, 215_700, 1_250_000, 1_250_500, 5):
        assert _format_dt(millimes) == fmt(millimes)
    assert _format_dt(50_000) == "50 DT"
    assert _format_dt(20_500) == "20,5 DT"
