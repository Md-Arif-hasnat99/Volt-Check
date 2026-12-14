"""Prediction helper for the saved SOH models.

Used by the notebook to show examples. The backend has its own loader because
it runs inside a container with different paths.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features import FEATURE_COLUMNS

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[1] / "models"


def load_models(model_dir: Path = DEFAULT_MODEL_DIR) -> tuple[dict, dict[str, dict[str, float]]]:
    models = {
        name: joblib.load(model_dir / f"soh_{name}.joblib")
        for name in ("low", "mid", "high")
    }
    metadata = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    ranges = {column: metadata["feature_ranges"][column] for column in FEATURE_COLUMNS}
    return models, ranges


def predict_soh(
    cycle_index: float,
    temp_c: float,
    c_rate: float,
    model_dir: Path = DEFAULT_MODEL_DIR,
) -> dict[str, float]:
    """Return {low, mid, high} retention percent for one operating point.

    Inputs outside the training range are clipped, and the clipping is reported
    in the returned dict so nobody mistakes an extrapolation for a real answer.
    """
    models, ranges = load_models(model_dir)
    values = {"cycle_index": cycle_index, "temp_c": temp_c, "c_rate": c_rate}

    clipped: list[str] = []
    adjusted = {}
    for column in FEATURE_COLUMNS:
        low, high = ranges[column]["min"], ranges[column]["max"]
        value = float(values[column])
        fixed = float(np.clip(value, low, high))
        if fixed != value:
            clipped.append(f"{column}: {value} -> {fixed} (trained on {low}-{high})")
        adjusted[column] = fixed

    frame = pd.DataFrame([adjusted], columns=FEATURE_COLUMNS)
    low = float(np.clip(models["low"].predict(frame)[0], 0, 100))
    mid = float(np.clip(models["mid"].predict(frame)[0], 0, 100))
    high = float(np.clip(models["high"].predict(frame)[0], 0, 100))

    return {
        "low": round(min(low, mid), 1),
        "mid": round(mid, 1),
        "high": round(max(high, mid), 1),
        "clipped": clipped,
    }
