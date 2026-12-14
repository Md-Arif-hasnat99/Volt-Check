"""Placeholder response for step A1.

Every field in the contract is present with the right type, but the values are
the example numbers from ``docs/architecture.md``. Step A4 replaces this module
with the trained model plus the range, pricing and verdict services.
"""

from app.config import MODEL_VERSION
from app.schemas import (
    PredictRequest,
    PredictResponse,
    PricingResult,
    RangeResult,
    RemainingLife,
    Scenarios,
    Verdict,
)

STUB_HEALTH = 82
STUB_HEALTH_LOW = 78
STUB_HEALTH_HIGH = 86
STUB_FULL_CHARGE_KM = 178
STUB_DISCOUNT_INR = 45_000

ASSUMPTIONS = [
    "Trained on lab battery aging data, not fleet data",
    "Efficiency assumed at 6.0 km per kWh before adjustments",
    "Replacement cost assumed at Rs 9,000 per kWh",
]


def build_stub_response(payload: PredictRequest) -> PredictResponse:
    claimed_km = (
        int(round(payload.claimed_range_km))
        if payload.claimed_range_km is not None
        else None
    )
    discount_pct = (
        round(STUB_DISCOUNT_INR / payload.asking_price_inr * 100, 1)
        if payload.asking_price_inr is not None
        else None
    )

    return PredictResponse(
        health_pct=STUB_HEALTH,
        health_low=STUB_HEALTH_LOW,
        health_high=STUB_HEALTH_HIGH,
        range=RangeResult(
            full_charge_km=STUB_FULL_CHARGE_KM,
            claimed_km=claimed_km,
            scenarios=Scenarios(
                hot_city=168,
                hot_highway=149,
                cool_city=184,
                cool_highway=163,
            ),
        ),
        remaining_life=RemainingLife(years=3.5, km=70_000, threshold_pct=70),
        pricing=PricingResult(
            replacement_cost_inr=270_000,
            cost_per_remaining_km_inr=3.86,
            suggested_discount_inr=STUB_DISCOUNT_INR,
            suggested_discount_pct=discount_pct,
        ),
        verdict=Verdict.NEGOTIATE,
        verdict_reason=(
            "Battery is in decent shape but has used a fair chunk of its life. "
            "Ask for a discount."
        ),
        assumptions=ASSUMPTIONS,
        model_version=MODEL_VERSION,
    )
