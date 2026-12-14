"""Contract tests for the API surface (docs/test.md section 3)."""

import time

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

VALID_BODY = {
    "battery_kwh": 30.2,
    "age_years": 4,
    "km_driven": 62_000,
    "charging_habit": "mixed",
    "climate": "hot_humid",
    "driving_style": "city",
    "claimed_range_km": 250,
    "asking_price_inr": 900_000,
}


def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model_version": "v1"}


def test_predict_returns_the_full_contract_shape():
    response = client.post("/predict", json=VALID_BODY)
    assert response.status_code == 200

    body = response.json()

    # Top level, exact keys and types from docs/architecture.md.
    assert set(body) == {
        "health_pct",
        "health_low",
        "health_high",
        "range",
        "remaining_life",
        "pricing",
        "verdict",
        "verdict_reason",
        "assumptions",
        "model_version",
    }
    assert isinstance(body["health_pct"], int)
    assert isinstance(body["health_low"], int)
    assert isinstance(body["health_high"], int)
    assert body["health_low"] <= body["health_pct"] <= body["health_high"]
    assert isinstance(body["verdict_reason"], str) and body["verdict_reason"]
    assert isinstance(body["assumptions"], list) and body["assumptions"]
    assert isinstance(body["model_version"], str)

    assert set(body["range"]) == {"full_charge_km", "claimed_km", "scenarios"}
    assert set(body["range"]["scenarios"]) == {
        "hot_city",
        "hot_highway",
        "cool_city",
        "cool_highway",
    }
    assert body["range"]["claimed_km"] == 250

    assert set(body["remaining_life"]) == {"years", "km", "threshold_pct"}

    assert set(body["pricing"]) == {
        "replacement_cost_inr",
        "cost_per_remaining_km_inr",
        "suggested_discount_inr",
        "suggested_discount_pct",
    }
    assert body["pricing"]["suggested_discount_pct"] is not None
    assert body["verdict"] in {"BUY", "NEGOTIATE", "AVOID"}


def test_optional_fields_come_back_as_null():
    body = {
        key: value
        for key, value in VALID_BODY.items()
        if key not in {"claimed_range_km", "asking_price_inr"}
    }
    response = client.post("/predict", json=body)
    assert response.status_code == 200

    result = response.json()
    assert result["range"]["claimed_km"] is None
    assert result["pricing"]["suggested_discount_pct"] is None
    # The rupee discount is based on the replacement cost, so it stays.
    assert result["pricing"]["suggested_discount_inr"] is not None


def test_boundaries_are_accepted():
    body = dict(VALID_BODY, battery_kwh=10, age_years=0, km_driven=0)
    assert client.post("/predict", json=body).status_code == 200

    body = dict(VALID_BODY, battery_kwh=120, age_years=15, km_driven=400_000)
    assert client.post("/predict", json=body).status_code == 200


def test_out_of_range_values_are_rejected():
    assert client.post("/predict", json=dict(VALID_BODY, battery_kwh=5)).status_code == 422
    assert client.post("/predict", json=dict(VALID_BODY, age_years=16)).status_code == 422
    assert (
        client.post("/predict", json=dict(VALID_BODY, km_driven=500_000)).status_code
        == 422
    )
    assert (
        client.post("/predict", json=dict(VALID_BODY, claimed_range_km=10)).status_code
        == 422
    )


def test_bad_enum_and_missing_field_are_rejected():
    assert (
        client.post("/predict", json=dict(VALID_BODY, climate="tropical")).status_code
        == 422
    )
    body = dict(VALID_BODY)
    del body["km_driven"]
    assert client.post("/predict", json=body).status_code == 422


def test_cors_allows_the_local_frontend():
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_warm_response_is_fast():
    """The first call pays for loading the models. The next ones must not."""
    client.post("/predict", json=VALID_BODY)

    started = time.perf_counter()
    response = client.post("/predict", json=VALID_BODY)
    elapsed = time.perf_counter() - started

    assert response.status_code == 200
    assert elapsed < 1.0, f"warm request took {elapsed:.2f}s"
