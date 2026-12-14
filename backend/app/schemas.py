"""Pydantic models that mirror the API contract exactly.

The contract lives in ``docs/architecture.md`` section 2. Change that file
first, then tell the other person, then change this file.
"""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ChargingHabit(str, Enum):
    """How the car was mostly charged."""

    mostly_fast = "mostly_fast"
    mixed = "mixed"
    mostly_slow = "mostly_slow"


class Climate(str, Enum):
    """Where the car was mostly driven."""

    hot_humid = "hot_humid"
    moderate = "moderate"
    cold = "cold"


class DrivingStyle(str, Enum):
    """What kind of driving the car mostly did."""

    city = "city"
    mixed = "mixed"
    highway = "highway"


class Verdict(str, Enum):
    """The one-word answer the buyer came for."""

    BUY = "BUY"
    NEGOTIATE = "NEGOTIATE"
    AVOID = "AVOID"


class PredictRequest(BaseModel):
    """What the buyer tells us. No car model needed."""

    model_config = ConfigDict(extra="forbid")

    battery_kwh: float = Field(
        ..., ge=10, le=120, description="Battery size in kWh"
    )
    age_years: float = Field(
        ..., ge=0, le=15, description="Vehicle age in years"
    )
    km_driven: float = Field(
        ..., ge=0, le=400_000, description="Total distance driven in km"
    )
    charging_habit: ChargingHabit
    climate: Climate
    driving_style: DrivingStyle
    claimed_range_km: float | None = Field(
        default=None, ge=20, le=800, description="Range the seller claims"
    )
    asking_price_inr: float | None = Field(
        default=None, gt=0, description="Asking price in rupees"
    )


class Scenarios(BaseModel):
    """Real-world range for each climate and driving combination."""

    hot_city: int
    hot_highway: int
    cool_city: int
    cool_highway: int


class RangeResult(BaseModel):
    full_charge_km: int
    claimed_km: int | None
    scenarios: Scenarios


class RemainingLife(BaseModel):
    years: float
    km: int
    threshold_pct: int


class PricingResult(BaseModel):
    replacement_cost_inr: int
    cost_per_remaining_km_inr: float
    suggested_discount_inr: int
    # null when the buyer did not give an asking price
    suggested_discount_pct: float | None


class PredictResponse(BaseModel):
    """The full report, exactly as the frontend expects it."""

    health_pct: int
    health_low: int
    health_high: int
    range: RangeResult
    remaining_life: RemainingLife
    pricing: PricingResult
    verdict: Verdict
    verdict_reason: str
    assumptions: list[str]
    model_version: str


class HealthResponse(BaseModel):
    """Used by the uptime pinger and the frontend wake-up check."""

    status: str
    model_version: str
