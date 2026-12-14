# Training the state of health model

Everything here produces three small files that the backend loads at startup:

- `soh_low.joblib` (10th percentile), `soh_mid.joblib` (50th), `soh_high.joblib` (90th)
- `feature_columns.json` and `metadata.json`

## Data

Source: NASA Ames Prognostics Center of Excellence, Li-ion Battery Aging
Datasets. Official page: https://c3.nasa.gov/dashlink/resources/133/

Lab data from 18650 cells rated 2.0 Ah, cycled until capacity faded. It is not
fleet or vehicle data.

The `.mat` files are **not** committed (they are large and `ml/data/raw/` is in
`.gitignore`). Download these 12 files into `ml/data/raw/`:

```
B0005 B0006 B0007 B0018      # canonical set, 24 C, 168/132 discharge cycles
B0025 B0026 B0027 B0028      # 24 C, 4 A square-wave load
B0029 B0030 B0031 B0032      # 43 C, 4 A load
```

Public mirrors exist (for example the `BatteryAgingARC-FY08Q4` and
`BatteryAgingARC_25-44` folders in GitHub repositories that mirror the NASA
data). The numbers in the notebook and README came from files downloaded from
such mirrors; if a file does not match the structure printed in step 1, stop.

The following cells are also in the NASA release but are **not used**: B0033,
B0034, B0036, B0041-B0044. Their discharge logs contain long stretches of
implausibly low capacity (0.05-0.7 Ah on a 2.0 Ah cell) that the dataset README
itself says are not fully understood. The exact reason for each exclusion is in
`ml/src/features.py`.

## Run it

```
cd ml
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
jupyter notebook notebooks/train_soh.ipynb
```

Run the cells top to bottom. The notebook writes the models to `ml/models/`,
copies them to `backend/app/models/`, and copies the two plots to `docs/`.

To run it headless:

```
python -m nbconvert --to notebook --execute --inplace notebooks/train_soh.ipynb
```

## What the notebook does not do

- No calendar aging: a parked car still ages and this data cannot show it.
- No pack-level effects (cell imbalance, thermal management, BMS limits).
- No fleet validation. Real-world range and pack behaviour are modeled
  assumptions, stated in the app and the README.
