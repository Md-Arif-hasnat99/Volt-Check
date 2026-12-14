"""Load the Oxford Battery Degradation Dataset (.mat) and build a training table.

Each cell has discharge capacity measured at regular cycle intervals
(0, 100, 200, ... up to ~8200). From each cycle we extract:

* cycle_index   -- the cycle number
* temp_c        -- mean temperature during discharge (Celsius)
* c_rate        -- average C-rate derived from discharge duration (~1.0)
* capacity_ah   -- discharge capacity in Ah
* soh_pct       -- capacity as a percent of the cell's first-cycle capacity

The .mat file is gitignored (ml/data/raw/), so this script is the only
thing committed. Re-run it whenever the raw file changes.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.io

# MATLAB serial day 719529 = 1970-01-01 (Unix epoch)
MATLAB_TO_UNIX_DAYS = 719529


def _datenum_to_datetime(dn: float) -> datetime:
    """Convert a MATLAB serial date number to a Python datetime."""
    return datetime(1970, 1, 1) + timedelta(days=(float(dn) - MATLAB_TO_UNIX_DAYS))


def _cycle_records(cell_struct, cell_id: str) -> list[dict]:
    """Extract one row per measured cycle from a single cell struct."""
    records = []
    cyc_fields = [f for f in cell_struct._fieldnames if f.startswith("cyc")]
    cycle_nums = sorted(int(f[3:]) for f in cyc_fields)

    first_capacity = None

    for cyc_num in cycle_nums:
        cyc = getattr(cell_struct, f"cyc{cyc_num:04d}")[0, 0]
        dc = cyc.C1dc[0, 0]

        t = dc.t.flatten()
        q = dc.q.flatten()
        T = dc.T.flatten()

        start = _datenum_to_datetime(t.min())
        end = _datenum_to_datetime(t.max())
        duration_h = (end - start).total_seconds() / 3600.0

        capacity = float(q.max() - q.min())  # Ah discharged
        if first_capacity is None:
            first_capacity = capacity

        soh_pct = capacity / first_capacity * 100.0
        avg_current = capacity / duration_h if duration_h > 0 else float("nan")
        c_rate = avg_current / capacity if capacity > 0 else 1.0

        records.append(
            {
                "cell_id": cell_id,
                "cycle_index": float(cyc_num),
                "temp_c": float(T.mean()),
                "c_rate": float(c_rate),
                "capacity_ah": capacity,
                "soh_pct": soh_pct,
            }
        )

    return records


def load_oxford(mat_path: str | Path) -> pd.DataFrame:
    """Load all cells from the Oxford .mat file into one DataFrame."""
    mat = scipy.io.loadmat(str(mat_path), squeeze_me=False, struct_as_record=False)

    all_rows = []
    for i in range(1, 9):
        key = f"Cell{i}"
        if key not in mat:
            continue
        cell_struct = mat[key][0, 0]
        all_rows.extend(_cycle_records(cell_struct, cell_id=key))

    df = pd.DataFrame(all_rows)
    return df


def main() -> None:
    raw_dir = Path("ml/data/raw")
    processed_dir = Path("ml/data/processed")
    processed_dir.mkdir(parents=True, exist_ok=True)

    # Only process the Oxford degradation dataset (Cell1-Cell8 structure).
    mat_files = sorted(raw_dir.glob("Oxford*.mat"))
    if not mat_files:
        raise FileNotFoundError(f"No Oxford .mat files found in {raw_dir}")

    frames = []
    for mat_file in mat_files:
        print(f"Loading {mat_file} ...")
        df = load_oxford(mat_file)
        print(f"  {len(df)} cycle rows across {df['cell_id'].nunique()} cells")
        frames.append(df)

    data = pd.concat(frames, ignore_index=True)

    # Drop rows with missing/invalid values.
    # A few Oxford cycles contain a temperature spike/cycle that is not in the
    # pack's normal 40–42°C operating range. They look like outliers in the
    # measured C1dc payload, not real degradation signal.
    data = data.dropna(subset=["cycle_index", "temp_c", "c_rate", "soh_pct"])
    data = data[(data["soh_pct"] > 0) & (data["soh_pct"] <= 100)]
    data = data[(data["temp_c"] >= 35.0) & (data["temp_c"] <= 45.0)]
    data = data[(data["c_rate"] >= 0.5) & (data["c_rate"] <= 1.5)]

    # Save processed dataset
    out_path = processed_dir / "oxford_cycles.csv"
    data.to_csv(out_path, index=False)
    print(f"\nSaved {len(data)} rows to {out_path}")
    print(data.groupby("cell_id").agg(
        cycles=("cycle_index", "count"),
        first_cycle=("cycle_index", "min"),
        last_cycle=("cycle_index", "max"),
        first_soh=("soh_pct", "first"),
        last_soh=("soh_pct", "last"),
        temp_c=("temp_c", "mean"),
        c_rate=("c_rate", "mean"),
    ))
    print(f"\nOverall SOH range: {data.soh_pct.min():.1f}% - {data.soh_pct.max():.1f}%")
    print(f"Cycle index range: {data.cycle_index.min():.0f} - {data.cycle_index.max():.0f}")
    print(f"Temp range: {data.temp_c.min():.1f} - {data.temp_c.max():.1f} C")
    print(f"C-rate range: {data.c_rate.min():.2f} - {data.c_rate.max():.2f}")


if __name__ == "__main__":
    main()
