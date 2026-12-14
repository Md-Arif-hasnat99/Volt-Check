"""Evaluate the quantile models on batteries they have never seen."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: write PNGs, never open a window

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error

from src.features import FEATURE_COLUMNS, TARGET_COLUMN
from src.train import baseline_errors, fit_models, predict_band

# Token colours from docs/design-principles.md, so the plots match the app.
INK = "#EAF2E6"
INK_2 = "#9DB3A2"
AMBER = "#F2A93B"
GOOD = "#4CC47A"
BAD = "#D9533F"
BG = "#08120C"


def _style(ax) -> None:
    ax.set_facecolor(BG)
    ax.tick_params(colors=INK_2, labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(INK_2)
        spine.set_linewidth(0.6)
    ax.grid(color=INK_2, alpha=0.15, linewidth=0.5)


def evaluate_models(
    train_df: pd.DataFrame, test_df: pd.DataFrame, figures_dir: Path
) -> tuple[dict[str, float], dict[str, object]]:
    """Fit on train, score on held-out batteries, save the two plots."""
    models = fit_models(train_df)
    band = predict_band(models, test_df)
    y_test = test_df[TARGET_COLUMN].to_numpy()

    mae_mid = float(mean_absolute_error(y_test, band["pred_mid"]))
    rmse_mid = float(np.sqrt(mean_squared_error(y_test, band["pred_mid"])))
    baselines = baseline_errors(train_df, test_df)

    inside = (y_test >= band["pred_low"].to_numpy()) & (y_test <= band["pred_high"].to_numpy())
    metrics = {
        "mae_mid": round(mae_mid, 3),
        "rmse_mid": round(rmse_mid, 3),
        "mae_train_mean": round(baselines["mae_train_mean"], 3),
        "mae_linear_regression": round(baselines["mae_linear_regression"], 3),
        "band_coverage": round(float(inside.mean()), 3),
        "band_mean_width": round(float((band["pred_high"] - band["pred_low"]).mean()), 3),
        "test_rows": int(len(test_df)),
    }

    figures_dir.mkdir(parents=True, exist_ok=True)

    # (a) predicted vs actual
    fig, ax = plt.subplots(figsize=(5.2, 5.2), dpi=130, facecolor=BG)
    ax.scatter(y_test, band["pred_mid"], s=10, color=AMBER, alpha=0.8, linewidths=0)
    ax.plot([0, 100], [0, 100], color=INK_2, linewidth=0.8, linestyle="--")
    ax.set_xlim(0, 105)
    ax.set_ylim(0, 105)
    ax.set_xlabel("Actual retention (%)", color=INK_2, fontsize=9)
    ax.set_ylabel("Predicted retention (%)", color=INK_2, fontsize=9)
    ax.set_title("Predicted vs actual, held-out batteries", color=INK, fontsize=10)
    _style(ax)
    fig.tight_layout()
    fig.savefig(figures_dir / "predicted_vs_actual.png", facecolor=BG)
    plt.close(fig)

    # (b) retention curves per test battery with the band
    batteries = sorted(test_df["battery_id"].unique())
    fig, axes = plt.subplots(
        len(batteries), 1, figsize=(6.4, 2.0 * len(batteries)), dpi=130, facecolor=BG,
        squeeze=False,
    )
    for ax, battery_id in zip(axes[:, 0], batteries):
        mask = test_df["battery_id"] == battery_id
        subset = test_df[mask].sort_values("cycle_index")
        band_subset = band.loc[subset.index]
        ax.plot(subset["cycle_index"], subset[TARGET_COLUMN], color=INK, linewidth=1.2,
                label="actual")
        ax.plot(subset["cycle_index"], band_subset["pred_mid"], color=AMBER, linewidth=1.0,
                label="mid")
        ax.fill_between(subset["cycle_index"], band_subset["pred_low"], band_subset["pred_high"],
                        color=AMBER, alpha=0.18, linewidth=0, label="10-90% band")
        ax.axhline(70, color=BAD, linewidth=0.7, linestyle=":")
        ax.set_title(str(battery_id), color=INK, fontsize=9, loc="left")
        ax.set_ylabel("Retention %", color=INK_2, fontsize=8)
        ax.legend(facecolor=BG, edgecolor=INK_2, labelcolor=INK_2, fontsize=7, loc="lower left")
        _style(ax)
    axes[-1, 0].set_xlabel("Discharge cycle", color=INK_2, fontsize=9)
    fig.tight_layout()
    fig.savefig(figures_dir / "test_curves.png", facecolor=BG)
    plt.close(fig)

    return metrics, models


def sanity_checks(models: dict, feature_ranges: dict[str, dict[str, float]]) -> dict[str, bool]:
    """The checks from docs/test.md section 1, printed as PASS or FAIL.

    A failure is reported, never hidden.
    """
    rng = np.random.default_rng(42)
    count = 1000
    sample = pd.DataFrame(
        {
            column: rng.uniform(feature_ranges[column]["min"], feature_ranges[column]["max"], count)
            for column in FEATURE_COLUMNS
        }
    )

    band = predict_band(models, sample)
    results = {
        "ordering": bool(
            (band["pred_low"] <= band["pred_mid"]).all()
            and (band["pred_mid"] <= band["pred_high"]).all()
        ),
        "bounds": bool((band.min().min() >= 0) and (band.max().max() <= 100)),
    }

    # Same temperature and current, growing cycle count: mid must not go up.
    cycle_axis = pd.DataFrame(
        {
            "cycle_index": np.linspace(
                feature_ranges["cycle_index"]["min"], feature_ranges["cycle_index"]["max"], 60
            ),
            "temp_c": np.full(60, 24.0),
            "c_rate": np.full(60, 1.0),
        }
    )
    mid = predict_band(models, cycle_axis)["pred_mid"].to_numpy()
    results["monotonic_in_cycles"] = bool(np.all(np.diff(mid) <= 0.5))

    repeated = predict_band(models, sample.iloc[:50])
    results["deterministic"] = bool(repeated.equals(predict_band(models, sample.iloc[:50])))

    for name, passed in results.items():
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    return results
