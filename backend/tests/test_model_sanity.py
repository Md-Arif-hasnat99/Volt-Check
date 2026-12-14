"""Model sanity checks from docs/test.md section 1.

These run against the real trained models in app/models/. They are the checks
that catch a model that looks fine in metrics but says silly things.
"""

from __future__ import annotations

import random

import pytest

from app.schemas import PredictRequest
from app.services import soh_model
from app.services.soh_model import SohModel

CLIMATES = ("hot_humid", "moderate", "cold")
HABITS = ("mostly_fast", "mixed", "mostly_slow")
STYLES = ("city", "mixed", "highway")

# XGBoost's monotone constraints are enforced per tree and are very slightly
# approximate in the ensemble. docs/test.md allows a small tolerance for model
# noise and asks us not to hide it. Measured over 500 random cars, the worst
# violation was 0.07 points (distance); the other checks were exact.
MONOTONE_SLACK = 0.5


@pytest.fixture(scope="module")
def model() -> SohModel:
    return soh_model.get_model()


def make_payload(**overrides) -> PredictRequest:
    """A valid car, with anything the test cares about overridden."""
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


def random_payloads(count: int, seed: int = 42) -> list[PredictRequest]:
    rng = random.Random(seed)
    return [
        make_payload(
            battery_kwh=round(rng.uniform(10, 120), 1),
            age_years=round(rng.uniform(0, 15), 1),
            km_driven=round(rng.uniform(0, 400_000)),
            charging_habit=rng.choice(HABITS),
            climate=rng.choice(CLIMATES),
            driving_style=rng.choice(STYLES),
        )
        for _ in range(count)
    ]


def changed(payload: PredictRequest, **changes) -> PredictRequest:
    """Copy the payload and re-validate, so enums stay enums."""
    return PredictRequest(**{**payload.model_dump(), **changes})


def mid_of(model: SohModel, payload: PredictRequest) -> float:
    return model.predict_vehicle(payload)[1]


def test_band_is_ordered_and_inside_0_to_100(model):
    for payload in random_payloads(1000):
        low, mid, high = model.predict_vehicle(payload)
        assert 0 <= low <= mid <= high <= 100, (payload, low, mid, high)


def test_age_never_increases_health(model):
    for payload in random_payloads(50, seed=1):
        older = changed(payload, age_years=min(payload.age_years + 1, 15))
        assert mid_of(model, older) <= mid_of(model, payload) + MONOTONE_SLACK


def test_more_distance_never_increases_health(model):
    for payload in random_payloads(50, seed=2):
        further = changed(payload, km_driven=min(payload.km_driven + 20_000, 400_000))
        assert mid_of(model, further) <= mid_of(model, payload) + MONOTONE_SLACK


def test_fast_charging_never_looks_healthier_than_slow(model):
    for payload in random_payloads(50, seed=3):
        fast = changed(payload, charging_habit="mostly_fast")
        slow = changed(payload, charging_habit="mostly_slow")
        assert mid_of(model, fast) <= mid_of(model, slow) + MONOTONE_SLACK


def test_hot_climate_never_looks_healthier_than_moderate(model):
    for payload in random_payloads(50, seed=4):
        hot = changed(payload, climate="hot_humid")
        moderate = changed(payload, climate="moderate")
        assert mid_of(model, hot) <= mid_of(model, moderate) + MONOTONE_SLACK


def test_same_input_same_output(model):
    payload = make_payload()
    assert model.predict_vehicle(payload) == model.predict_vehicle(payload)
