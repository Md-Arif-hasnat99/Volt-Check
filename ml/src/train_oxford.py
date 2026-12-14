"""Train and evaluate the three SOH quantile models on Oxford lab cycles.

This is separate from the NASA pipeline so the existing artifacts and code stay
intact until Oxford results are reviewed. Hold out whole cells (never rows)
so the test set contains unseen batteries.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error
from xgboost import XGBRegressor

from src.train import ALPHAS, MODEL_PARAMS, MONOTONE_CONSTRAINTS

FEATURE_COLUMNS = ["cycle_index", "temp_c", "c_rate"]
TARGET_COLUMN = "soh_pct"
TEST_CELLS = ("Cell5", "Cell6")


def make_model(alpha: float) -> XGBRegressor:
    return XGBRegressor(
        objective="reg:quantileerror",
        quantile_alpha=alpha,
        monotone_constraints=MONOTONE_CONSTRAINTS,
        **MODEL_PARAMS,
    )


def load_table() -> pd.DataFrame:
    table = pd.read_csv(Path("ml/data/processed/oxford_cycles.csv"))
    table = table.rename(columns={"cell_id": "battery_id", "soh_pct": "retention_pct"})
    table = table.sort_values(["battery_id", "cycle_index"]).reset_index(drop=True)
    return table


def split(table: pd.DataFrame):
    test_mask = table["battery_id"].isin(TEST_CELLS)
    return table[~test_mask].reset_index(drop=True), table[test_mask].reset_index(drop=True)


def fit_models(train: pd.DataFrame) -> dict[str, XGBRegressor]:
    x = train[FEATURE_COLUMNS]
    y = train["retention_pct"]
    return {name: make_model(alpha).fit(x, y) for name, alpha in ALPHAS.items()}


def predict_band(models: dict[str, XGBRegressor], frame: pd.DataFrame) -> pd.DataFrame:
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


def evaluate(train: pd.DataFrame, test: pd.DataFrame) -> tuple[dict, dict[str, XGBRegressor], pd.DataFrame]:
    models = fit_models(train)
    band = predict_band(models, test)
    y = test["retention_pct"].to_numpy()

    mae_mid = mean_absolute_error(y, band["pred_mid"])
    rmse_mid = mean_squared_error(y, band["pred_mid"])
    rmse_mid = float(np.sqrt(rmse_mid))

    mean_pred = np.full(len(test), train["retention_pct"].mean())
    mae_mean = mean_absolute_error(y, mean_pred)

    linear = LinearRegression().fit(train[FEATURE_COLUMNS], train["retention_pct"])
    mae_linear = mean_absolute_error(y, linear.predict(test[FEATURE_COLUMNS]))

    inside = (y >= band["pred_low"].to_numpy()) & (y <= band["pred_high"].to_numpy())

    metrics = {
        "mae_mid": round(float(mae_mid), 3),
        "rmse_mid": round(rmse_mid, 3),
        "mae_train_mean": round(float(mae_mean), 3),
        "mae_linear_regression": round(float(mae_linear), 3),
        "band_coverage": round(float(inside.mean()), 3),
        "band_mean_width": round(float((band["pred_high"] - band["pred_low"]).mean()), 3),
        "test_rows": int(len(test)),
        "train_rows": int(len(train)),
    }

    return metrics, models, band


def save_plots(test: pd.DataFrame, band: pd.DataFrame, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(5.2, 5.2), dpi=130)
    ax.scatter(test["retention_pct"], band["pred_mid"], s=12, alpha=0.8)
    ax.plot([60, 100], [60, 100], color="#777777", linestyle="--", linewidth=0.8)
    ax.set_xlim(60, 105)
    ax.set_ylim(60, 105)
    ax.set_xlabel("Actual SOH (%)")
    ax.set_ylabel("Predicted SOH (%)")
    ax.set_title("Oxford — predicted vs actual, held-out cells")
    fig.tight_layout()
    fig.savefig(out_dir / "predicted_vs_actual.png")
    plt.close(fig)

    cells = sorted(test["battery_id"].unique())
    fig, axes = plt.subplots(len(cells), 1, figsize=(6.4, 2.4 * len(cells)), squeeze=False)
    for ax, cell in zip(axes[:, 0], cells):
        subset = test[test["battery_id"] == cell].sort_values("cycle_index")
        subset_band = band.loc[subset.index]
        ax.plot(subset["cycle_index"], subset["retention_pct"], label="actual", linewidth=1.2)
        ax.plot(subset["cycle_index"], subset_band["pred_mid"], label="mid", linewidth=1.0)
        ax.fill_between(
            subset["cycle_index"], subset_band["pred_low"], subset_band["pred_high"],
            alpha=0.18, linewidth=0, label="10-90% band"
        )
        ax.axhline(70, color="#D9533F", linewidth=0.7, linestyle=":")
        ax.set_title(cell, loc="left", fontsize=9)
        ax.set_ylabel("SOH %")
        ax.legend(fontsize=7, loc="lower left")
    axes[-1, 0].set_xlabel("Cycle index")
    fig.tight_layout()
    fig.savefig(out_dir / "test_curves.png")
    plt.close(fig)


def sanity_checks(models: dict[str, XGBRegressor], table: pd.DataFrame) -> dict[str, bool]:
    rng = np.random.default_rng(42)
    ranges = {
        col: (float(table[col].min()), float(table[col].max()))
        for col in FEATURE_COLUMNS
    }
    sample = pd.DataFrame(
        {col: rng.uniform(lo, hi, 1000) for col, (lo, hi) in ranges.items()}
    )
    band = predict_band(models, sample)

    axis = pd.DataFrame(
        {
            "cycle_index": np.linspace(ranges["cycle_index"][0], ranges["cycle_index"][1], 60),
            "temp_c": np.full(60, 40.5),
            "c_rate": np.full(60, 1.0),
        }
    )
    mid_cycle = predict_band(models, axis)["pred_mid"].to_numpy()

    results = {
        "ordering": bool((band["pred_low"] <= band["pred_mid"]).all() and (band["pred_mid"] <= band["pred_high"]).all()),
        "bounds": bool(band.min().min() >= 0 and band.max().max() <= 100),
        "monotonic_in_cycles": bool(np.all(np.diff(mid_cycle) <= 0.5)),
        "deterministic": bool(predict_band(models, sample.iloc[:50]).equals(predict_band(models, sample.iloc[:50]))),
    }
    return results


def main() -> None:
    table = load_table()
    train, test = split(table)

    print(f"Train: {len(train)} rows, {train.battery_id.nunique()} cells")
    print(f"Test:  {len(test)} rows, {test.battery_id.nunique()} held-out cells ({TEST_CELLS})")

    metrics, models, band = evaluate(train, test)
    print("\nEvaluation:")
    for key, value in metrics.items():
        print(f"  {key}: {value}")

    sanity = sanity_checks(models, table)
    print("\nSanity:")
    for key, passed in sanity.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {key}")

    model_dir = Path("ml/models_oxford")
    model_dir.mkdir(parents=True, exist_ok=True)
    for name, model in models.items():
        joblib.dump(model, model_dir / f"soh_{name}.joblib")

    (model_dir / "feature_columns.json").write_text(
        json.dumps(FEATURE_COLUMNS), encoding="utf-8"
    )

    reached = []
    for _, group in table.groupby("battery_id"):
        at_70 = group[group["retention_pct"] <= 70]
        if len(at_70):
            reached.append(float(at_70["cycle_index"].iloc[0]))

    reference_life = float(np.median(reached)) if reached else float(table["cycle_index"].max())

    feature_ranges = {
        col: {"min": float(table[col].min()), "max": float(table[col].max())}
        for col in FEATURE_COLUMNS
    }

    metadata = {
        "dataset": "Oxford Battery Degradation Dataset 1",
        "training_date": "2026-12-14",
        "source_batteries": sorted(table["battery_id"].unique()),
        "held_out_test_batteries": list(TEST_CELLS),
        "feature_columns": FEATURE_COLUMNS,
        "target_column": "retention_pct",
        "feature_ranges": feature_ranges,
        "nasa_reference_life_cycles": reference_life,
        "reference_life_basis": "median observed cycle to 70% across Oxford cells",
        "model_params": {
            **MODEL_PARAMS,
            "alphas": ALPHAS,
            "monotone_constraints": MONOTONE_CONSTRAINTS,
        },
        "evaluation": metrics,
        "sanity_checks": sanity,
    }
    (model_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    save_plots(test, band, model_dir)
    print(f"\nSaved Oxford artifacts to {model_dir}")


if __name__ == "__main__":
    main()
