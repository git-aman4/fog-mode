"""Single source of truth for all Fog Mode domain thresholds and parameters."""

from __future__ import annotations

VERSION = "1.0.0"
DATA_SOURCE_TIMETABLE = "curated-sample"
PROVIDER_REPLAY = "replay-sim"
PROVIDER_EXTERNAL = "external-live"
PROVIDER_RAILRADAR = "railradar-live"
WEATHER_SOURCE_OPEN_METEO = "open-meteo"
WEATHER_SOURCE_SCENARIO = "scenario-preset"
WEATHER_SOURCE_DEFAULT = "default-clear"

# Uncertainty model (minutes)
SIGMA_BASE_MIN = 4.0
K_AGE_SIGMA_PER_MIN = 0.35
SIGMA_SUSPECT_SPIKE_MIN = 10.0
GLITCH_JUMP_THRESHOLD_MIN = 30.0
GLITCH_CORROBORATE_THRESHOLD_MIN = 20.0
DRIFT_MIN_SLOPE = -0.10  # min delay gained per min elapsed
DRIFT_MAX_SLOPE = 0.35  # cap conservative creep projection
DRIFT_MAX_HORIZON_MIN = 45.0
DRIFT_PROJ_MIN = -5.0
DRIFT_PROJ_MAX = 25.0

# Data quality age cutoffs (minutes since last valid observation)
FRESH_MAX_AGE_MIN = 8.0
AGING_MAX_AGE_MIN = 15.0
PATCHY_MAX_AGE_MIN = 30.0

# Fog severity factor (multiplier on age-based sigma growth)
FOG_CLEAR_FACTOR = 1.0  # visibility > 5000 m
FOG_MIST_FACTOR = 1.3  # 1000 < visibility <= 5000 m
FOG_MODERATE_FACTOR = 1.6  # 200 <= visibility <= 1000 m (or WMO 45)
FOG_DENSE_FACTOR = 2.0  # visibility < 200 m (or WMO 48)

# Platform transfer model (minutes)
XFER_SAME_PLATFORM_MIN = 2.5
XFER_SAME_PLATFORM_SIGMA = 1.0
XFER_SAME_ISLAND_MIN = 4.5
XFER_SAME_ISLAND_SIGMA = 1.5
XFER_BASE_FOB_MIN = 8.5
XFER_PER_ISLAND_GAP_MIN = 1.5
XFER_FOB_SIGMA = 2.5
XFER_FAR_CROSS_FOB_MIN = 13.0
XFER_FAR_CROSS_FOB_SIGMA = 3.5
XFER_UNKNOWN_MEAN_MIN = 10.0
XFER_UNKNOWN_SIGMA = 5.5
ELEVATOR_ABSENT_PENALTY_MIN = 5.0

MOBILITY_MULTIPLIERS: dict[str, float] = {
    "solo_light": 1.00,
    "heavy_winter_luggage": 1.35,
    "family_kids": 1.50,
    "elderly_wheelchair": 1.85,
}
MOBILITY_LABELS: dict[str, str] = {
    "solo_light": "Solo · light bag",
    "heavy_winter_luggage": "Heavy winter luggage",
    "family_kids": "Family / kids",
    "elderly_wheelchair": "Elderly / wheelchair",
}
ALLOWED_EXTRA_CUSHIONS: tuple[int, ...] = (0, 5, 10)

# Winter crowd/fog FOB add-on (minutes). Same PF/island takes 50% of this add-on.
FOB_ADDON_CLEAR_MIN = 0.0
FOB_ADDON_MIST_MIN = 1.5
FOB_ADDON_FOG_MIN = 2.5
FOB_ADDON_DENSE_MIN = 4.0

# Conservative Leg-2 delay credit
LEG2_DELAY_CREDIT_FRACTION = 0.50
LEG2_DELAY_CREDIT_MAX_MIN = 30.0

# Risk bands by P(miss) — escalation thresholds
BAND_ORDER: list[str] = ["SAFE", "WATCH", "HIGH_RISK", "CRITICAL", "MISSED"]
THRESH_WATCH = 0.20
THRESH_HIGH_RISK = 0.45
THRESH_CRITICAL = 0.72
THRESH_MISSED = 0.92
BAND_ESCALATION_THRESHOLDS: dict[str, float] = {
    "SAFE": 0.0,
    "WATCH": THRESH_WATCH,
    "HIGH_RISK": THRESH_HIGH_RISK,
    "CRITICAL": THRESH_CRITICAL,
    "MISSED": THRESH_MISSED,
}

# Hysteresis & alert gating
HYSTERESIS_DROP = 0.12
RECOVERY_CONFIRM_PINGS = 2
ALERT_COOLDOWN_MIN = 15.0
BLIND_SPOT_MIN_PMISS = 0.35
DECISION_WINDOW_URGENT_MIN = 90.0
DECISION_WINDOW_SUPPRESS_WATCH_MIN = 240.0

# Sensitivity warning threshold
PLATFORM_SHIFT_WARNING_DELTA = 0.25

# Alternatives ranking
ALT_BEST_MIN_PCATCH = 0.85
ALT_FASTEST_MIN_PCATCH = 0.60
ALT_MIN_LIST_PCATCH = 0.20

# Naive baseline comparator (intentionally mirrors fixed-threshold weaknesses)
NAIVE_FIXED_INTERCHANGE_MIN = 15.0
NAIVE_STALE_CUTOFF_MIN = 10.0
NAIVE_ALERT_BUFFER_MIN = 15.0

# Adaptive EventBridge cadence (minutes)
EVAL_INTERVAL_ACTIVE_MIN = 1
EVAL_INTERVAL_SAFE_MIN = 5
# Live (RailRadar) journeys poll less aggressively to respect API quotas.
EVAL_INTERVAL_LIVE_ACTIVE_MIN = 3
EVAL_INTERVAL_LIVE_SAFE_MIN = 10
LIVE_POLL_LEAD_MIN = 120  # start polling this long before Leg 1 departs its boarding station
LIVE_POLL_TAIL_MIN = 30  # keep polling this long after scheduled hub arrival

# Caps
DECISION_LOG_MAX_ENTRIES = 30
OBSERVATION_TTL_DAYS = 7
MAX_JOURNEYS_SCAN = 100
WEATHER_CACHE_TTL_MIN = 30
MAX_EMAIL_LEN = 120
MAX_LABEL_LEN = 80

# SNS actionable event types (must match CloudFormation FilterPolicy & subscribe API)
SNS_ACTIONABLE_EVENT_TYPES: list[str] = [
    "BLIND_SPOT",
    "HIGH_RISK",
    "CRITICAL",
    "MISSED",
    "PLATFORM_SHIFT_AT_RISK",
    "RECOVERED",
]
