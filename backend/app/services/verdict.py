"""The one-word answer: BUY, NEGOTIATE or AVOID, plus one plain sentence."""

from __future__ import annotations

from app import config
from app.schemas import Verdict

REASONS = {
    Verdict.BUY: (
        "Battery looks strong. Fair to go ahead if the rest of the car checks out."
    ),
    Verdict.NEGOTIATE: (
        "Battery's in decent shape, but it has used a good chunk of its life. "
        "Ask for a discount."
    ),
    Verdict.AVOID: (
        "This battery is close to the end of its life. A replacement will cost "
        "a lot, so think twice."
    ),
}


def decide(health_pct: int, health_low: int, health_high: int) -> tuple[Verdict, str]:
    """Thresholds come from config. The low and high estimates widen the call.

    A score is only a BUY when the low end still clears the bar, and it is only
    an AVOID when the high end fails it.
    """
    if (
        health_pct >= config.BUY_MIN_HEALTH
        and health_low >= config.BUY_MIN_HEALTH - config.VERDICT_LOW_MARGIN
    ):
        verdict = Verdict.BUY
    elif (
        health_pct < config.AVOID_MAX_HEALTH
        or health_high < config.AVOID_MAX_HEALTH + config.VERDICT_HIGH_MARGIN
    ):
        verdict = Verdict.AVOID
    else:
        verdict = Verdict.NEGOTIATE

    return verdict, REASONS[verdict]
