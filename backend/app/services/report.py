"""Put the pieces together into the response the contract promises.

The route stays thin: it validates the request, calls ``build_report``, returns.
"""

from __future__ import annotations

from app import config
from app.schemas import (
    PredictRequest,
    PredictResponse,
    RemainingLife,
)
from app.services import pricing, range_calc, soh_model, verdict


def build_assumptions() -> list[str]:
    """The honest footnote on every report. The numbers come from config."""
    return [
        "Trained on lab battery aging data, not fleet data",
        (
            f"Efficiency assumed at {config.BASE_EFFICIENCY_KM_PER_KWH:.1f} km per kWh "
            "before adjustments"
        ),
        (
            f"Replacement cost assumed at Rs {config.REPLACEMENT_COST_INR_PER_KWH:,} "
            "per kWh"
        ),
        f"Battery treated as end of life at {config.RETIREMENT_THRESHOLD_PCT}% health",
        (
            f"About {config.EV_REFERENCE_CYCLE_LIFE:,} full cycles assumed before a "
            f"real pack drops to {config.RETIREMENT_THRESHOLD_PCT}%"
        ),
        (
            "Your climate and charging habit are applied as stress adjustments, "
            "not measured"
        ),
    ]


def _round_band(low: float, mid: float, high: float) -> tuple[int, int, int]:
    """Round to whole percent without ever breaking low <= mid <= high."""
    low_i, mid_i, high_i = int(round(low)), int(round(mid)), int(round(high))
    return min(low_i, mid_i), mid_i, max(high_i, mid_i)


def build_report(payload: PredictRequest) -> PredictResponse:
    model = soh_model.get_model()
    low, mid, high = _round_band(*model.predict_vehicle(payload))
    life_years, life_km = model.remaining_life(payload)

    range_result = range_calc.calculate(payload, health_pct=mid)
    pricing_result = pricing.calculate(payload, health_pct=mid, remaining_km=life_km)
    word, reason = verdict.decide(health_pct=mid, health_low=low, health_high=high)

    return PredictResponse(
        health_pct=mid,
        health_low=low,
        health_high=high,
        range=range_result,
        remaining_life=RemainingLife(
            years=life_years,
            km=life_km,
            threshold_pct=config.RETIREMENT_THRESHOLD_PCT,
        ),
        pricing=pricing_result,
        verdict=word,
        verdict_reason=reason,
        assumptions=build_assumptions(),
        model_version=config.MODEL_VERSION,
    )
