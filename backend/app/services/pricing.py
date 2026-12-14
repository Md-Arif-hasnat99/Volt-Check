"""Replacement cost, cost per remaining km and the discount to ask for."""

from __future__ import annotations

from app import config
from app.schemas import PredictRequest, PricingResult


def _round_rupees(value: float) -> int:
    step = config.PRICE_ROUND_TO
    return int(round(value / step) * step)


def replacement_cost_inr(battery_kwh: float) -> int:
    """What a new pack of this size would cost, in rupees."""
    return _round_rupees(battery_kwh * config.REPLACEMENT_COST_INR_PER_KWH)


def used_fraction(health_pct: float) -> float:
    """How much of the pack's life has been used, 0 to 1.

    Zero at 100 percent health, one at the retirement threshold.
    """
    span = 100 - config.RETIREMENT_THRESHOLD_PCT
    fraction = (100 - health_pct) / span
    return float(min(max(fraction, 0.0), 1.0))


def suggested_discount_inr(health_pct: float, battery_kwh: float) -> int:
    """The rupee amount to ask off, based on used-up pack value."""
    cost = battery_kwh * config.REPLACEMENT_COST_INR_PER_KWH
    return _round_rupees(cost * used_fraction(health_pct) * config.DISCOUNT_WEIGHT)


def suggested_discount_pct(
    discount_inr: int, asking_price_inr: float | None
) -> float | None:
    """Discount as a share of the asking price, or None when no price was given."""
    if not asking_price_inr:
        return None
    return round(discount_inr / asking_price_inr * 100, 1)


def cost_per_remaining_km_inr(replacement_inr: float, remaining_km: int) -> float:
    """Replacement cost spread over the distance the pack has left.

    No remaining distance means no meaningful cost per km, so it returns 0.0
    rather than dividing by zero.
    """
    if remaining_km <= 0:
        return 0.0
    return round(replacement_inr / remaining_km, config.COST_PER_KM_DECIMALS)


def calculate(
    payload: PredictRequest, health_pct: float, remaining_km: int
) -> PricingResult:
    """The whole pricing block of the report."""
    replacement = replacement_cost_inr(payload.battery_kwh)
    discount = suggested_discount_inr(health_pct, payload.battery_kwh)
    return PricingResult(
        replacement_cost_inr=replacement,
        cost_per_remaining_km_inr=cost_per_remaining_km_inr(replacement, remaining_km),
        suggested_discount_inr=discount,
        suggested_discount_pct=suggested_discount_pct(
            discount, payload.asking_price_inr
        ),
    )
