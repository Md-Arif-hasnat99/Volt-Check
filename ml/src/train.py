"""Train the three quantile models: low (10th), mid (50th), high (90th).

XGBoost is used instead of LightGBM on purpose: LightGBM refuses
``monotone_constraints`` together with the quantile objective, and the sanity
checks in docs/test.md need a prediction that cannot rise as the cycle count
rises. docs/architecture.md allows either library.

The trees are deliberately small. There are only a few dozen cells here and a
big model would memorise them.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from xgboost import XGBRegressor

from src.features import FEATURE_COLUMNS, TARGET_COLUMN

ALPHAS = {"low": 0.1, "mid": 0.5, "high": 0.9}

MODEL_PARAMS = {
    "n_estimators": 300,
    "learning_rate": 0.05,
    "max_depth": 3,  # about 8 leaves per tree
    "min_child_weight": 20,
    "reg_lambda": 1.0,
    "subsample": 0.9,
    "random_state": 42,
    "n_jobs": 1,  # deterministic
}

# A battery cannot get healthier as it ages, hotter or harder-worked. Enforce
# that in the booster: -1 means "prediction cannot go up when this feature
# rises". XGBoost reads one value per column, in FEATURE_COLUMNS order, so this
# is cycle_index, temp_c, c_rate. docs/test.md section 1 asks for all three.
MONOTONE_CONSTRAINTS = "(-1,-1,-1)"


def make_quantile_model(alpha: float) -> XGBRegressor:
    return XGBRegressor(
        objective="reg:quantileerror",
        quantile_alpha=alpha,
        monotone_constraints=MONOTONE_CONSTRAINTS,
        **MODEL_PARAMS,
    )


def fit_models(train_df: pd.DataFrame) -> dict[str, XGBRegressor]:
    """Fit low, mid and high on the same rows."""
    x = train_df[FEATURE_COLUMNS]
    y = train_df[TARGET_COLUMN]
    return {name: make_quantile_model(alpha).fit(x, y) for name, alpha in ALPHAS.items()}


def predict_band(models: dict[str, XGBRegressor], frame: pd.DataFrame) -> pd.DataFrame:
    """Predict and clean up: clip to 0-100 and force low <= mid <= high."""
    x = frame[FEATURE_COLUMNS]
    low = np.clip(models["low"].predict(x), 0, 100)
    mid = np.clip(models["mid"].predict(x), 0, 100)
    high = np.clip(models["high"].predict(x), 0, 100)

    return pd.DataFrame(
        {
            "pred_low": np.minimum(low, mid),
            "pred_mid": mid,
            "pred_high": np.maximum(high, mid),
        },
        index=frame.index,
    )


def baseline_errors(train_df: pd.DataFrame, test_df: pd.DataFrame) -> dict[str, float]:
    """Two honest baselines: predict the training mean, and a plain line fit."""
    y_test = test_df[TARGET_COLUMN]

    mean_prediction = np.full(len(test_df), train_df[TARGET_COLUMN].mean())
    mae_mean = float(mean_absolute_error(y_test, mean_prediction))

    linear = LinearRegression().fit(
        train_df[FEATURE_COLUMNS], train_df[TARGET_COLUMN]
    )
    mae_linear = float(
        mean_absolute_error(y_test, linear.predict(test_df[FEATURE_COLUMNS]))
    )

    return {"mae_train_mean": mae_mean, "mae_linear_regression": mae_linear}
