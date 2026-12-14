"""Real-world range for the four weather and driving combinations.

The backend always returns all four. The buyer's own answers only decide which
one the UI highlights.
"""

from __future__ import annotations

from app import config
from app.schemas import PredictRequest, RangeResult, Scenarios


def full_charge_km(battery_kwh: float, health_pct: float) -> int:
    """Usable range on a full charge before weather and traffic adjustments."""
    return int(
        round(battery_kwh * (health_pct / 100) * config.BASE_EFFICIENCY_KM_PER_KWH)
    )


def scenario_km(full_km: float, climate: str, style: str) -> int:
    """One scenario, with both multipliers applied."""
    return int(round(full_km * config.CLIMATE_MULT[climate] * config.STYLE_MULT[style]))


def build_scenarios(full_km: float) -> Scenarios:
    return Scenarios(
        hot_city=scenario_km(full_km, "hot", "city"),
        hot_highway=scenario_km(full_km, "hot", "highway"),
        cool_city=scenario_km(full_km, "cool", "city"),
        cool_highway=scenario_km(full_km, "cool", "highway"),
    )


def calculate(payload: PredictRequest, health_pct: float) -> RangeResult:
    """The whole range block of the report."""
    full_km = full_charge_km(payload.battery_kwh, health_pct)
    return RangeResult(
        full_charge_km=full_km,
        claimed_km=(
            int(round(payload.claimed_range_km))
            if payload.claimed_range_km is not None
            else None
        ),
        scenarios=build_scenarios(full_km),
    )
