"""Turn the raw NASA .mat files into the cycle table used for training.

Every assumption is written down here because this is where lab cell data gets
bent into something that looks like a car battery.

Source: NASA Ames Prognostics Center of Excellence, Li-ion Battery Aging
Datasets. https://c3.nasa.gov/dashlink/resources/133/

What the raw data is: 18650 cells (2.0 Ah rated) cycled in a lab until their
capacity fades. Discharge cycles record capacity, current and temperature.

What it is not: it is not a car. One discharge cycle here is one equivalent
full cycle of the pack, which is why the vehicle bridge in the backend scales
vehicle cycles by the reference life computed from this table.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.io import loadmat

# Rated capacity of the NASA 18650 cells, in Ah. Used to turn amps into C-rate.
RATED_CAPACITY_AH = 2.0

# Feature names. The backend and the saved models use exactly these.
FEATURE_COLUMNS = ["cycle_index", "temp_c", "c_rate"]
TARGET_COLUMN = "retention_pct"

# Retention above this is a measurement bump, not real recovery.
RETENTION_WARN_PCT = 105.0

# A pack is treated as end of life at this retention.
END_OF_LIFE_PCT = 70.0

# Batteries held out for evaluation. Picked by hand so both temperature groups
# (24 C and 43 C) appear in the test set. Never split by random rows.
TEST_BATTERIES = ("B0007", "B0018", "B0031")

# Cells used for training and evaluation.
#
# B0005-B0007 and B0018 are the canonical NASA set: cycled to about 70 percent
# retention, all at 24 C, at different discharge currents.
# B0025-B0032 add a 43 C group and a different load profile.
#
# Left out on purpose: B0033, B0034, B0036 and B0041-B0044. Their discharge
# logs contain long stretches of implausibly low capacity (0.05-0.7 Ah on a
# 2.0 Ah cell). The dataset README for B0041-B0044 says this behaviour is not
# fully understood. Fitting on those rows would teach the model nonsense, so
# they are excluded and the exclusion is recorded here and in the README.
BATTERIES_USED = (
    "B0005",
    "B0006",
    "B0007",
    "B0018",
    "B0025",
    "B0026",
    "B0027",
    "B0028",
    "B0029",
    "B0030",
    "B0031",
    "B0032",
)

EXCLUDED_BATTERIES = {
    "B0033": "early cycles read 0.07-0.7 Ah on a 2.0 Ah cell",
    "B0034": "early cycles read 0.7 Ah, initial capacity unreliable",
    "B0036": "one discharge reads 2.44 Ah, above rated capacity",
    "B0041": "42 of 67 discharges read under 0.7 Ah (README: not fully analyzed)",
    "B0042": "47 of 112 discharges read under 0.7 Ah (README: not fully analyzed)",
    "B0043": "long low-capacity stretch (README: not fully analyzed)",
    "B0044": "long low-capacity stretch (README: not fully analyzed)",
}



def _ambient_temp_c(cycle) -> float:
    """Read the ambient temperature of one cycle.

    It is stored as a scalar in practice, but the README describes an array per
    cycle, so handle both. If it is missing we stop rather than guess.
    """
    values = np.atleast_1d(np.asarray(cycle.ambient_temperature, dtype=float))
    values = values[np.isfinite(values)]
    if values.size == 0:
        raise ValueError("A discharge cycle has no ambient temperature. Stop here.")
    return float(np.median(values))


def _capacity_ah(discharge_data) -> float:
    """Discharge capacity in Ah, or NaN when the cycle has none."""
    raw = getattr(discharge_data, "Capacity", np.nan)
    values = np.atleast_1d(np.asarray(raw, dtype=float))
    values = values[np.isfinite(values)]
    return float(values[0]) if values.size else float("nan")


def load_battery(path: Path) -> pd.DataFrame:
    """One row per discharge cycle for a single .mat file."""
    mat = loadmat(path, struct_as_record=False, squeeze_me=True)
    names = [key for key in mat if not key.startswith("__")]
    if len(names) != 1:
        raise ValueError(f"{path.name}: expected one battery key, found {names}")

    battery_id = names[0]
    cycles = np.atleast_1d(mat[battery_id].cycle)

    rows: list[dict] = []
    discharge_index = 0
    for cycle in cycles:
        if getattr(cycle, "type", "") != "discharge":
            continue

        # Count every discharge run, including ones we later drop, so the index
        # stays tied to the physical sequence of the experiment.
        discharge_index += 1

        data = cycle.data
        current = np.asarray(data.Current_measured, dtype=float)
        mean_abs_current = float(np.nanmean(np.abs(current))) if current.size else np.nan

        rows.append(
            {
                "battery_id": battery_id,
                "cycle_index": discharge_index,
                "capacity_ah": _capacity_ah(data),
                "temp_c": _ambient_temp_c(cycle),
                "mean_abs_discharge_current_a": mean_abs_current,
                "c_rate": mean_abs_current / RATED_CAPACITY_AH,
            }
        )

    return pd.DataFrame(rows)


def load_cycle_table(raw_dir: Path, batteries: tuple[str, ...] = BATTERIES_USED) -> pd.DataFrame:
    """Load the chosen batteries and add retention_pct.

    Initial capacity is the median of the first three valid discharge
    capacities. Retention is capacity as a percent of that. No smoothing: real
    capacity bumps up and down, and hiding that would flatter the model.
    """
    raw_dir = Path(raw_dir)
    missing = [b for b in batteries if not (raw_dir / f"{b}.mat").exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing .mat files in {raw_dir}: {missing}. See ml/data/README.md."
        )

    frames = [load_battery(raw_dir / f"{b}.mat") for b in batteries]
    table = pd.concat(frames, ignore_index=True)
    rows_before = len(table)

    table = table.replace([np.inf, -np.inf], np.nan)
    table = table.dropna(subset=["capacity_ah", "temp_c", "c_rate"])
    table = table[table["capacity_ah"] > 0].copy()
    dropped = rows_before - len(table)

    initial = (
        table.sort_values(["battery_id", "cycle_index"])
        .groupby("battery_id")["capacity_ah"]
        .apply(lambda s: float(np.median(s.head(3))))
    )
    table["initial_capacity_ah"] = table["battery_id"].map(initial)
    table[TARGET_COLUMN] = table["capacity_ah"] / table["initial_capacity_ah"] * 100

    table = table.sort_values(["battery_id", "cycle_index"]).reset_index(drop=True)
    table.attrs["dropped_rows"] = dropped
    return table


def rows_above_warn(table: pd.DataFrame) -> pd.DataFrame:
    """Cycles where retention reads above 105 percent. Reported, not removed."""
    return table[table[TARGET_COLUMN] > RETENTION_WARN_PCT]


def battery_summary(table: pd.DataFrame) -> pd.DataFrame:
    """One line per battery: how it was run and how far it faded."""
    records = []
    for battery_id, group in table.groupby("battery_id", sort=True):
        group = group.sort_values("cycle_index")
        at_threshold = group[group[TARGET_COLUMN] <= END_OF_LIFE_PCT]
        records.append(
            {
                "battery_id": battery_id,
                "cycles": int(len(group)),
                "temp_c": float(group["temp_c"].iloc[0]),
                "c_rate": round(float(group["c_rate"].median()), 3),
                "first_retention_pct": round(float(group[TARGET_COLUMN].iloc[0]), 1),
                "last_retention_pct": round(float(group[TARGET_COLUMN].iloc[-1]), 1),
                "cycle_at_70pct": (
                    int(at_threshold["cycle_index"].iloc[0]) if len(at_threshold) else None
                ),
            }
        )
    return pd.DataFrame(records)


def nasa_reference_life_cycles(table: pd.DataFrame) -> float:
    """Median cycles-to-70-percent across batteries that actually got there.

    The backend scales a vehicle's equivalent full cycles by this number, so
    lab cycle counts and real car cycle counts are on the same scale.
    """
    summary = battery_summary(table)
    reached = summary["cycle_at_70pct"].dropna()
    if reached.empty:
        raise ValueError("No battery reached 70 percent retention. Check the data.")
    return float(np.median(reached))


def split_by_battery(
    table: pd.DataFrame, test_batteries: tuple[str, ...] = TEST_BATTERIES
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hold out whole batteries, never rows, so the test set is unseen cells."""
    known = set(table["battery_id"].unique())
    missing = [b for b in test_batteries if b not in known]
    if missing:
        raise ValueError(f"Test batteries not in the table: {missing}")

    test_mask = table["battery_id"].isin(test_batteries)
    train_df = table[~test_mask].reset_index(drop=True)
    test_df = table[test_mask].reset_index(drop=True)
    return train_df, test_df


def feature_ranges(table: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Min and max of each feature. Saved so predictions can be clipped."""
    return {
        column: {
            "min": float(table[column].min()),
            "max": float(table[column].max()),
        }
        for column in FEATURE_COLUMNS
    }
