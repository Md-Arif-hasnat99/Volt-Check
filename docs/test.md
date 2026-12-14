---
name: test
description: Test plan for VoltCheck. Model sanity checks, API tests, UI checks, and the pre-submission checklist including the cold-start test.
use_when: Writing or running tests, reviewing a change, or preparing to submit.
---

# Test plan

Keep tests small and fast. The goal is catching what would embarrass us in front of judges, not full coverage.

## 1. Model checks (Part A, `ml/` and `backend/tests/`)

**Accuracy**

- Hold out data by battery or cell, not by random rows, so the test set is truly unseen.
- Report MAE and a simple baseline (e.g. predicting the mean). The model must beat the baseline. Put both numbers in the README.
- Plot predicted vs actual health and keep the image in `docs/` for the README.

**Sanity (turn these into automated tests)**

| Check | Expectation |
|---|---|
| Ordering | `health_low <= health_pct <= health_high` for 1,000 random valid inputs |
| Bounds | Health is always between 0 and 100 |
| Age | Holding everything else fixed, older never gives higher health |
| Distance | More km never gives higher health |
| Charging | `mostly_fast` never gives higher health than `mostly_slow`, all else equal |
| Heat | `hot_humid` never gives higher health than `moderate`, all else equal |
| Determinism | Same input gives the same output twice |

If a monotonic check fails by a small amount because of model noise, either smooth the model (monotonic constraints in the gradient boosting library) or document the exception. Do not hide it.

## 2. Business logic tests (`backend/tests/`)

- `range_calc`: with health 100, `battery_kwh 30`, base efficiency 6, the `cool_city` result equals `30 * 6 * 0.95 * 1.05`. Hot results are lower than cool results. Highway results are lower than city results.
- `pricing`: health 100 gives discount 0. Health at or below the retirement threshold gives the maximum discount. No division by zero when remaining km is 0.
- `verdict`: a table-driven test with edge cases at exactly 85, 70, and the low/high bounds.
- Missing optional inputs return `null` for `claimed_km` and `suggested_discount_pct`, and never crash.

## 3. API tests (`backend/tests/test_predict.py`)

- `GET /health` returns 200 and `status: ok`.
- `POST /predict` with a valid body returns 200 and every field in the contract, with the right types.
- Boundary inputs (min and max of each range) return 200.
- Out-of-range values, wrong enums, missing required fields return 422 with a readable `detail`.
- Response time on a warm server stays under about 1 second.
- CORS header present for the frontend origin.

Run with `pytest` from `backend/`.

## 4. Frontend checks (Part B)

Manual is fine. Do each at 360px and at desktop width.

| Area | Check |
|---|---|
| Form | Required fields block submit. Errors appear under the right field. Segmented controls work by keyboard. Hint chips fill the battery field |
| Sample car | One click fills the form and the check runs |
| Loading | Loader shows. After about 2 seconds the wake-up text appears. No blank screen |
| Report | Gauge, chart, verdict and assumptions all render. Verdict shows the word, not just color |
| Optional fields | With and without claimed range and asking price, both look right |
| Share link | Copy link, open it in a private window, same report appears with no backend call |
| Broken link | Edit the link to garbage. Friendly message and a way back |
| Download | PNG or PDF opens, looks clean, text readable |
| Errors | Stop the backend. UI shows the error message and a retry, not a crash |
| Motion | Turn on reduced motion in the OS. Animations calm down |
| Palette | Search the CSS for blue or purple values and gradients. There should be none |
| Build | `npm run build` passes with no errors |

## 5. Contract test (both people)

- Frontend `lib/types.ts` matches the response in `docs/architecture.md`.
- Run the frontend against the real backend once with the sample car and confirm every field renders.
- If anyone changes the contract, rerun this test.

## 6. Pre-submission checklist (do on the live links, not localhost)

**Cold start**

- [ ] Leave the backend idle long enough to sleep. Open the frontend and run a check. The wake-up message shows and the result still arrives.
- [ ] Uptime pinger is active and pointing at `/health`.

**Live demo**

- [ ] Frontend URL opens in a private window with no setup
- [ ] Sample car works end to end on the live site
- [ ] Share link from the live site opens correctly
- [ ] Works on a real phone
- [ ] No console errors on the happy path
- [ ] `NEXT_PUBLIC_API_URL` points to the deployed backend, not localhost

**Repo**

- [ ] README has: problem, how it works, data source and license, MAE vs baseline, limitations, live link, video link, how to run locally
- [ ] No secrets or large raw datasets committed
- [ ] `docs/` folder present

**Video (2-3 minutes)**

- [ ] Opens with the buyer's problem, not the tech
- [ ] Shows the sample car, the gauge, the range chart, the verdict, and the share link
- [ ] States the limitations in one honest sentence
- [ ] Audio is clear

**Submission**

- [ ] All links tested from a different device or network
- [ ] Submitted at least several hours before the deadline (20 Dec)
