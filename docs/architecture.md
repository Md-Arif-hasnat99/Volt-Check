---
name: architecture
description: System design for VoltCheck. API contract (source of truth), ML approach, range/pricing/verdict logic, deployment, folder responsibilities.
use_when: Working on the backend, model, API calls from the frontend, or deployment. The API contract section binds both people.
---

# Architecture

## 1. Overview

```
Browser (Next.js on Vercel)
   |  POST /predict  (JSON)
   v
FastAPI (Hugging Face Spaces or Render)
   |-- services/soh_model.py   -> health + low/high (3 quantile models)
   |-- services/range_calc.py  -> 4 range scenarios
   |-- services/pricing.py     -> replacement cost, cost per km, discount
   |-- services/verdict.py     -> BUY / NEGOTIATE / AVOID
   v
JSON response -> frontend renders report -> result encoded in URL for sharing
```

No database. No auth. The model files are loaded once at startup.

## 2. API contract (source of truth)

Change this section first, then tell the other person, then change code.

### GET /health

Returns `{ "status": "ok", "model_version": "string" }`. Used by the uptime pinger and the frontend wake-up check.

### POST /predict

**Request**

```json
{
  "battery_kwh": 30.2,
  "age_years": 4,
  "km_driven": 62000,
  "charging_habit": "mixed",
  "climate": "hot_humid",
  "driving_style": "city",
  "claimed_range_km": 250,
  "asking_price_inr": 900000
}
```

| Field | Type | Rule |
|---|---|---|
| battery_kwh | number | required, 10 to 120 |
| age_years | number | required, 0 to 15 |
| km_driven | number | required, 0 to 400000 |
| charging_habit | enum | required: `mostly_fast`, `mixed`, `mostly_slow` |
| climate | enum | required: `hot_humid`, `moderate`, `cold` |
| driving_style | enum | required: `city`, `mixed`, `highway` |
| claimed_range_km | number | optional, 20 to 800 |
| asking_price_inr | number | optional, above 0 |

**Response 200**

```json
{
  "health_pct": 82,
  "health_low": 78,
  "health_high": 86,
  "range": {
    "full_charge_km": 178,
    "claimed_km": 250,
    "scenarios": {
      "hot_city": 168,
      "hot_highway": 149,
      "cool_city": 184,
      "cool_highway": 163
    }
  },
  "remaining_life": {
    "years": 3.5,
    "km": 70000,
    "threshold_pct": 70
  },
  "pricing": {
    "replacement_cost_inr": 270000,
    "cost_per_remaining_km_inr": 3.86,
    "suggested_discount_inr": 45000,
    "suggested_discount_pct": 5.0
  },
  "verdict": "NEGOTIATE",
  "verdict_reason": "Battery is in decent shape but has used a fair chunk of its life. Ask for a discount.",
  "assumptions": [
    "Trained on lab battery aging data, not fleet data",
    "Efficiency assumed at 6.0 km per kWh before adjustments",
    "Replacement cost assumed at Rs 9,000 per kWh"
  ],
  "model_version": "v1"
}
```

Notes:

- `claimed_km` is `null` when `claimed_range_km` is not sent. `suggested_discount_pct` is `null` when `asking_price_inr` is not sent. `suggested_discount_inr` is always returned (it is based on replacement cost, not on the asking price).
- Numbers are rounded: health to whole percent, range to whole km, rupees to nearest 100 (except cost per km: 2 decimals).
- `health_low <= health_pct <= health_high` always.
- `verdict` is one of `BUY`, `NEGOTIATE`, `AVOID`.

**Errors**

- `422` for validation errors (FastAPI default shape, plus a readable `detail`).
- `500` returns `{ "detail": "Something went wrong on our side. Try again." }`.
- CORS: allow the Vercel production origin and `http://localhost:3000`.

## 3. Model approach (Part A)

**Data.** Use a genuine public battery aging dataset (e.g. NASA Prognostics Li-ion aging data, CALCE, or Oxford). Document the exact source and license in `README.md`. These are lab, cell-level cycling data.

**Bridge from vehicle inputs to cell data.** Training happens on cycle-level data; the app takes vehicle-level inputs. Convert as follows and document every assumption:

- `equivalent_full_cycles = km_driven / (battery_kwh * BASE_EFFICIENCY_KM_PER_KWH)`
- **Scale the cycles.** The lab cells wear out in a couple of hundred cycles; a real EV pack lasts far longer. Use `cycle_index = equivalent_full_cycles * (nasa_reference_life_cycles / EV_REFERENCE_CYCLE_LIFE)`, where `nasa_reference_life_cycles` comes from `metadata.json` saved by the training notebook. Without this scaling every real car would look worn out.
- `temp_c` from `climate` via `CLIMATE_TEMP_C`, clipped to the training range
- `c_rate` from `charging_habit` via `CHARGE_C_RATE` (a stress proxy taken from the min, median and max seen in `metadata.json`; the lab data varies discharge current, not charging habit)
- `age_years`: the lab data has no calendar aging, so subtract `age_years * CALENDAR_LOSS_PCT_PER_YEAR` from low, mid and high as an explicit, documented adjustment

Model inputs are exactly `cycle_index`, `temp_c`, `c_rate` (see `feature_columns.json`). To train the models, use `docs/colab-ml-prompt.md`.

**Target.** Capacity retention (state of health, percent of original).

**Models.** Gradient boosting (XGBoost or LightGBM). Train three quantile models: 10th, 50th and 90th percentile, saved as `soh_low`, `soh_mid`, `soh_high`. Report mid as `health_pct`, low and high as the range. Enforce ordering after prediction: `low = min(low, mid)`, `high = max(high, mid)`.

**Honesty.** Lab to vehicle mapping is an approximation. State this in the README and in the `assumptions` array of every response. Never claim fleet validation.

## 4. Business logic (Part A, `backend/app/services/`)

All constants live in `backend/app/config.py`.

```python
# config.py (defaults, all editable, all documented as assumptions)
BASE_EFFICIENCY_KM_PER_KWH = 6.0
CLIMATE_MULT   = {"hot": 0.88, "cool": 0.95}      # range multiplier by scenario
STYLE_MULT     = {"city": 1.05, "highway": 0.90}  # range multiplier by driving
REPLACEMENT_COST_INR_PER_KWH = 9000
RETIREMENT_THRESHOLD_PCT = 70
EV_REFERENCE_CYCLE_LIFE = 1500      # assumption: full cycles a typical EV pack lasts to the threshold
CALENDAR_LOSS_PCT_PER_YEAR = 1.0    # assumption: health lost per year regardless of use
CLIMATE_TEMP_C = {"hot_humid": 35, "moderate": 25, "cold": 10}   # assumption, clipped to training range
CHARGE_C_RATE = {"mostly_slow": None, "mixed": None, "mostly_fast": None}  # fill from min/median/max in metadata.json
DISCOUNT_WEIGHT = 0.6
BUY_MIN_HEALTH = 85
AVOID_MAX_HEALTH = 70
```

### range_calc.py

```
full_charge_km = battery_kwh * (health_pct / 100) * BASE_EFFICIENCY_KM_PER_KWH
scenario_km    = full_charge_km * CLIMATE_MULT[hot|cool] * STYLE_MULT[city|highway]
```

Return four scenarios: `hot_city`, `hot_highway`, `cool_city`, `cool_highway`. The user's own `climate` and `driving_style` pick which scenario the UI highlights; the backend always returns all four.

### pricing.py

```
replacement_cost = battery_kwh * REPLACEMENT_COST_INR_PER_KWH
used_fraction    = clamp((100 - health_pct) / (100 - RETIREMENT_THRESHOLD_PCT), 0, 1)
suggested_discount_inr = replacement_cost * used_fraction * DISCOUNT_WEIGHT
remaining_km     = estimated km left until health hits the threshold
cost_per_remaining_km = replacement_cost / remaining_km   (guard against divide by zero)
suggested_discount_pct = suggested_discount_inr / asking_price_inr * 100  (if price given)
```

Remaining life: estimate by projecting the median model forward (increase `equivalent_full_cycles` and `age_years` until predicted health crosses `RETIREMENT_THRESHOLD_PCT`, with a cap, e.g. 20 years). If already below threshold, return 0.

### verdict.py

```
if health_pct >= BUY_MIN_HEALTH and health_low >= BUY_MIN_HEALTH - 5: BUY
elif health_pct < AVOID_MAX_HEALTH or health_high < AVOID_MAX_HEALTH + 5: AVOID
else: NEGOTIATE
```

`verdict_reason` is one human sentence (see tone rules in `docs/design-principles.md`), chosen from a small set of templates.

## 5. Backend structure

```
backend/app/
├── main.py            FastAPI app, CORS, load models at startup
├── config.py          constants above
├── schemas.py         Pydantic request/response models (match the contract exactly)
├── routes/            predict.py, health.py
├── services/          soh_model.py, range_calc.py, pricing.py, verdict.py
└── models/            soh_low.joblib, soh_mid.joblib, soh_high.joblib
```

Deployment: `Dockerfile` for Hugging Face Spaces (port 7860) or Render. Model files are copied into `app/models/` so the image is self-contained. Pin dependency versions in `requirements.txt`.

## 6. Frontend responsibilities (Part B)

- `lib/api.ts` is the only file that calls the backend. Reads `NEXT_PUBLIC_API_URL`.
- `lib/types.ts` mirrors the contract above exactly.
- `lib/mockResponse.ts` returns the example response so the UI can be built before the backend exists.
- `lib/encodeReport.ts` turns `{ input, response }` into a URL-safe string (e.g. base64url of JSON) and back. The `/report` page reads it from the query string and renders without calling the backend.
- Before the first call, ping `/health`. If it takes more than about 2 seconds, show the wake-up banner. Retry `/predict` once on network failure.
- `lib/exportReport.ts` exports the report card as image or PDF client-side.

## 7. Hosting and operations

| Piece | Where | Notes |
|---|---|---|
| Frontend | Vercel (free) | Set `NEXT_PUBLIC_API_URL` |
| Backend | Hugging Face Spaces (Docker) or Render (free) | Free tiers sleep when idle |
| Uptime | UptimeRobot (free) pings `/health` every 5 min | Reduces cold starts |
| Training | Colab or Kaggle | Output: three `.joblib` files |

Free-tier limits change. Check each platform's current limits before relying on them.

## 8. Security and privacy

No personal data is collected. Inputs are not stored. No secrets in the repo. CORS is restricted to the known frontend origin plus localhost.
