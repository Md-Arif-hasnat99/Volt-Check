"""Every tunable number for VoltCheck lives here.

None of these are measurements. They are documented assumptions, chosen to be
plausible for an Indian used EV. They are repeated in the assumptions panel of
every report so the user can see what the number depends on.

Change values here, never inside the service modules.
"""

from pathlib import Path
from typing import Final

# --- Versions ---------------------------------------------------------
MODEL_VERSION: Final = "v1"

# --- Range model ------------------------------------------------------
# Usable km per kWh of battery capacity on a full charge, before adjustments.
BASE_EFFICIENCY_KM_PER_KWH: Final = 6.0

# Range multiplier by climate. Hot weather means AC load and faster fade.
CLIMATE_MULT: Final = {"hot": 0.88, "cool": 0.95}

# Range multiplier by driving style. Traffic is slower but regenerative.
STYLE_MULT: Final = {"city": 1.05, "highway": 0.90}

# --- Pricing model ----------------------------------------------------
# What a replacement pack costs in India, in rupees per kWh.
REPLACEMENT_COST_INR_PER_KWH: Final = 9000

# Below this health a pack is treated as end of life for a buyer.
RETIREMENT_THRESHOLD_PCT: Final = 70

# How much of the "used up" pack value is turned into a discount ask.
DISCOUNT_WEIGHT: Final = 0.6

# --- Verdict thresholds ----------------------------------------------
BUY_MIN_HEALTH: Final = 85
AVOID_MAX_HEALTH: Final = 70
# Confidence margin around the thresholds. Keeps a good score with a wide,
# low-side range from being called a straight BUY.
VERDICT_LOW_MARGIN: Final = 5
VERDICT_HIGH_MARGIN: Final = 5

# --- Remaining life projection ---------------------------------------
# Stop projecting after this many years. Anything longer is not believable.
MAX_PROJECTION_YEARS: Final = 20

# --- Rounding ---------------------------------------------------------
PRICE_ROUND_TO: Final = 100
COST_PER_KM_DECIMALS: Final = 2

# --- Model files ------------------------------------------------------
MODEL_DIR: Final = Path(__file__).resolve().parent / "models"

# --- Bridge from vehicle inputs to lab model inputs -------------------
# A real EV pack is assumed to last this many full cycles down to 70 percent.
# Lab cells fade in a couple of hundred cycles, so this rescales them onto the
# lab axis. It is the single biggest assumption in the whole model.
EV_REFERENCE_CYCLE_LIFE: Final = 7400

# Health lost per calendar year no matter how little the car is driven. The
# lab data has no calendar aging, so this is added by hand.
CALENDAR_LOSS_PCT_PER_YEAR: Final = 1.0

# Ambient temperature we assume for each climate answer, in Celsius. Clipped
# to the training range before the model sees it.
# Oxford lab temperatures are 40.2–41.7 C, so moderate/cold controls are
# clipped to the trained range; hot_humid is the worst case in the lab band.
CLIMATE_TEMP_C: Final = {"hot_humid": 41.7, "moderate": 40.5, "cold": 40.2}

# Charge stress proxy per habit: discharge C-rate min, median and max from the
# training data. The lab varied discharge current, not charging, so this stands
# in for charge stress. Recompute these if the training set changes.
# Oxford discharge C-rate varies from 1.0 to 1.48. Map buyer habits to
# slow/mixed/fast points inside that measured range.
CHARGE_C_RATE: Final = {
    "mostly_slow": 1.0,
    "mixed": 1.1,
    "mostly_fast": 1.48,
}

# Distance per year used for the remaining-life projection when age is zero.
DEFAULT_ANNUAL_KM: Final = 12_000

# How far apart the projection steps are, in years.
PROJECTION_STEP_YEARS: Final = 0.5

# --- HTTP -------------------------------------------------------------
# Extra origins can be added at deploy time with ALLOWED_ORIGINS, comma
# separated (for example the Vercel production URL).
DEFAULT_ALLOWED_ORIGINS: Final = ("http://localhost:3000",)
