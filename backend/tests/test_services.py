"""Business logic tests from docs/test.md section 2."""

from __future__ import annotations

import pytest

from app import config
from app.schemas import PredictRequest, Verdict
from app.services import pricing, range_calc, soh_model, verdict


def make_payload(**overrides) -> PredictRequest:
    body = {
        "battery_kwh": 30.0,
        "age_years": 4.0,
        "km_driven": 60_000.0,
        "charging_habit": "mixed",
        "climate": "moderate",
        "driving_style": "mixed",
    }
    body.update(overrides)
    return PredictRequest(**body)


# --- range_calc ---------------------------------------------------------


def test_full_charge_range_at_100_health():
    result = range_calc.calculate(make_payload(battery_kwh=30), health_pct=100)

    assert result.full_charge_km == 180  # 30 kWh * 6 km/kWh


def test_scenarios_follow_the_multipliers():
    result = range_calc.calculate(make_payload(battery_kwh=30), health_pct=100)

    # 30 * 6 * 0.95 * 1.05 = 179.55 for cool city, the best case.
    assert result.scenarios.cool_city == pytest.approx(179.55, abs=1)
    assert result.scenarios.hot_city < result.scenarios.cool_city
    assert result.scenarios.hot_highway < result.scenarios.hot_city
    assert result.scenarios.cool_highway < result.scenarios.cool_city


def test_claimed_range_is_rounded_or_null():
    with_claim = range_calc.calculate(
        make_payload(claimed_range_km=250.4), health_pct=90
    )
    without_claim = range_calc.calculate(make_payload(), health_pct=90)

    assert with_claim.claimed_km == 250
    assert without_claim.claimed_km is None


# --- pricing ------------------------------------------------------------


def test_healthy_pack_gets_no_discount():
    result = pricing.calculate(make_payload(), health_pct=100, remaining_km=100_000)

    assert result.replacement_cost_inr == 30 * config.REPLACEMENT_COST_INR_PER_KWH
    assert result.suggested_discount_inr == 0


def test_end_of_life_pack_gets_the_maximum_discount():
    result = pricing.calculate(make_payload(), health_pct=70, remaining_km=0)

    replacement = 30 * config.REPLACEMENT_COST_INR_PER_KWH
    assert result.suggested_discount_inr == pytest.approx(
        replacement * config.DISCOUNT_WEIGHT, abs=config.PRICE_ROUND_TO
    )


def test_no_division_by_zero_when_no_km_left():
    result = pricing.calculate(make_payload(), health_pct=60, remaining_km=0)

    assert result.cost_per_remaining_km_inr == 0.0


def test_discount_percent_needs_an_asking_price():
    with_price = pricing.calculate(
        make_payload(asking_price_inr=900_000), health_pct=80, remaining_km=50_000
    )
    without_price = pricing.calculate(
        make_payload(), health_pct=80, remaining_km=50_000
    )

    assert with_price.suggested_discount_pct is not None
    assert without_price.suggested_discount_pct is None


# --- remaining life -----------------------------------------------------


def test_remaining_life_is_projected_for_a_healthy_pack():
    model = soh_model.get_model()
    years, km = model.remaining_life(make_payload())

    assert years > 0
    assert km > 0
    assert km % 1000 == 0  # we deliberately round to the nearest 1,000 km


def test_remaining_life_is_zero_when_the_pack_is_done():
    model = soh_model.get_model()
    finished = make_payload(
        battery_kwh=10,
        age_years=15,
        km_driven=400_000,
        charging_habit="mostly_fast",
        climate="hot_humid",
    )

    assert model.predict_mid(finished) <= config.RETIREMENT_THRESHOLD_PCT
    assert model.remaining_life(finished) == (0.0, 0)


def test_remaining_life_stops_at_the_projection_cap():
    model = soh_model.get_model()
    new_car = make_payload(age_years=0, km_driven=0)

    years, _ = model.remaining_life(new_car)
    assert years <= config.MAX_PROJECTION_YEARS


# --- verdict ------------------------------------------------------------


@pytest.mark.parametrize(
    ("health", "low", "high", "expected"),
    [
        (90, 86, 95, Verdict.BUY),
        (85, 80, 90, Verdict.BUY),  # exactly on the BUY line, band clears the margin
        (85, 79, 90, Verdict.NEGOTIATE),  # good score, low side too wide
        (84, 80, 90, Verdict.NEGOTIATE),
        (82, 78, 86, Verdict.NEGOTIATE),
        (80, 70, 90, Verdict.NEGOTIATE),
        (72, 68, 74, Verdict.AVOID),  # band barely clears the threshold
        (69, 65, 74, Verdict.AVOID),  # below the threshold
        (95, 90, 99, Verdict.BUY),
        (0, 0, 0, Verdict.AVOID),
    ],
)
def test_verdict_table(health, low, high, expected):
    word, reason = verdict.decide(health, low, high)

    assert word == expected
    assert reason  # never an empty explanation
    assert reason[0].isupper()
