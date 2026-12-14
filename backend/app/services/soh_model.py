"""The battery health estimate: three quantile models plus the lab-to-car bridge.

This is the honest, fragile part of the app. The models were trained on lab
cells cycled at fixed currents. A real car is not that. The bridge from vehicle
inputs to model inputs is a set of documented assumptions, not a measurement,
and every number in it lives in ``app/config.py``.

The API contract (``docs/architecture.md`` section 3) fixes the bridge:

- equivalent full cycles from distance, then scaled onto the lab's cycle life
- ``temp_c`` from climate, clipped to the training range
- ``c_rate`` from charging habit, a stress proxy for the lab's discharge rate
- calendar aging subtracted afterwards, because the lab data has none
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app import config
from app.schemas import PredictRequest


class SohModel:
    """Loads the three saved quantile models once and answers health questions."""

    def __init__(self, model_dir: Path | str | None = None) -> None:
        directory = Path(model_dir or config.MODEL_DIR)
        try:
            self.models = {
                name: joblib.load(directory / f"soh_{name}.joblib")
                for name in ("low", "mid", "high")
            }
            self.metadata = json.loads(
                (directory / "metadata.json").read_text(encoding="utf-8")
            )
            self.feature_columns = tuple(
                json.loads(
                    (directory / "feature_columns.json").read_text(encoding="utf-8")
                )
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "Model files are missing. Copy ml/models/* into backend/app/models/."
            ) from exc

        self.feature_ranges = self.metadata["feature_ranges"]
        self.reference_life_cycles = float(self.metadata["nasa_reference_life_cycles"])

    # --- bridge from vehicle inputs to model inputs ---------------------

    def equivalent_full_cycles(self, battery_kwh: float, km_driven: float) -> float:
        """Distance to full pack cycles, then scaled onto the lab's cycle life.

        The lab cells fade in about 135 cycles; a real pack is assumed to last
        ``EV_REFERENCE_CYCLE_LIFE``. Without the scaling every used car would
        look worn out to the model.
        """
        per_cycle_km = battery_kwh * config.BASE_EFFICIENCY_KM_PER_KWH
        real_cycles = km_driven / per_cycle_km
        return real_cycles * (
            self.reference_life_cycles / config.EV_REFERENCE_CYCLE_LIFE
        )

    def _model_row(
        self, cycle_index: float, temp_c: float, c_rate: float
    ) -> pd.DataFrame:
        """One model input row, every value clipped to the training range."""
        values = {"cycle_index": cycle_index, "temp_c": temp_c, "c_rate": c_rate}
        clipped = {
            column: float(
                np.clip(
                    values[column],
                    self.feature_ranges[column]["min"],
                    self.feature_ranges[column]["max"],
                )
            )
            for column in self.feature_columns
        }
        return pd.DataFrame([clipped], columns=list(self.feature_columns))

    # --- predictions ----------------------------------------------------

    def predict_at(
        self,
        cycle_index: float,
        temp_c: float,
        c_rate: float,
        age_years: float,
    ) -> tuple[float, float, float]:
        """Low, mid and high state of health for one operating point.

        Takes plain numbers rather than a ``PredictRequest`` so the projection
        can look 20 years ahead without building a request that the schema
        would reject. Calendar aging is subtracted here as an explicit
        adjustment, then ordering is enforced.
        """
        row = self._model_row(cycle_index, temp_c, c_rate)
        raw = {
            name: float(np.clip(model.predict(row)[0], 0, 100))
            for name, model in self.models.items()
        }

        calendar_loss = config.CALENDAR_LOSS_PCT_PER_YEAR * max(age_years, 0.0)
        low = max(raw["low"] - calendar_loss, 0.0)
        mid = max(raw["mid"] - calendar_loss, 0.0)
        high = max(raw["high"] - calendar_loss, 0.0)
        return min(low, mid), mid, max(high, mid)

    def predict_vehicle(self, payload: PredictRequest) -> tuple[float, float, float]:
        """Low, mid and high state of health, before rounding."""
        return self.predict_at(
            cycle_index=self.equivalent_full_cycles(
                payload.battery_kwh, payload.km_driven
            ),
            temp_c=float(config.CLIMATE_TEMP_C[payload.climate.value]),
            c_rate=float(config.CHARGE_C_RATE[payload.charging_habit.value]),
            age_years=payload.age_years,
        )

    def predict_mid(self, payload: PredictRequest) -> float:
        """Mid estimate alone, used by the remaining-life projection."""
        return self.predict_vehicle(payload)[1]

    # --- how much life is left ------------------------------------------

    def annual_km(self, payload: PredictRequest) -> float:
        """Average distance per year. A brand new car gets the default rate."""
        if payload.age_years <= 0:
            return float(config.DEFAULT_ANNUAL_KM)
        return payload.km_driven / payload.age_years

    def remaining_life(self, payload: PredictRequest) -> tuple[float, int]:
        """Years and km until the mid estimate reaches the retirement threshold.

        The projection walks forward in steps, adding distance and age at the
        same time, and stops at the cap. If the pack is already below the
        threshold, it returns zero.
        """
        if self.predict_mid(payload) <= config.RETIREMENT_THRESHOLD_PCT:
            return 0.0, 0

        yearly_km = self.annual_km(payload)
        step = config.PROJECTION_STEP_YEARS
        years = 0.0
        while years < config.MAX_PROJECTION_YEARS:
            years = min(years + step, float(config.MAX_PROJECTION_YEARS))
            # Internal projection: past the form's input caps on purpose. The
            # model's cycle feature is clipped, and only age/km change here, so
            # model_copy is safe and avoids a validation error at the cap.
            future = payload.model_copy(
                update={
                    "km_driven": payload.km_driven + yearly_km * years,
                    "age_years": payload.age_years + years,
                }
            )
            if self.predict_mid(future) <= config.RETIREMENT_THRESHOLD_PCT:
                return round(years, 1), _round_km(yearly_km * years)

        return (
            float(config.MAX_PROJECTION_YEARS),
            _round_km(yearly_km * config.MAX_PROJECTION_YEARS),
        )


def _round_km(value: float) -> int:
    """Nearest 1,000 km. False precision on a guess would be dishonest."""
    return int(round(value / 1000.0) * 1000)


_MODEL: SohModel | None = None


def get_model() -> SohModel:
    """The process-wide model, loaded on first use."""
    global _MODEL
    if _MODEL is None:
        _MODEL = SohModel()
    return _MODEL


def load_at_startup() -> None:
    """Load the files before the first request so the first check is fast."""
    get_model()
