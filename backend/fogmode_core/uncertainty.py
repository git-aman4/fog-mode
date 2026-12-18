"""Arrival uncertainty envelope for patchy telemetry and winter fog creep."""

from __future__ import annotations

import math
import statistics
from datetime import datetime

from fogmode_core.constants import (
    AGING_MAX_AGE_MIN,
    DRIFT_MAX_HORIZON_MIN,
    DRIFT_MAX_SLOPE,
    DRIFT_MIN_SLOPE,
    DRIFT_PROJ_MAX,
    DRIFT_PROJ_MIN,
    FRESH_MAX_AGE_MIN,
    GLITCH_CORROBORATE_THRESHOLD_MIN,
    GLITCH_JUMP_THRESHOLD_MIN,
    K_AGE_SIGMA_PER_MIN,
    PATCHY_MAX_AGE_MIN,
    SIGMA_BASE_MIN,
    SIGMA_SUSPECT_SPIKE_MIN,
)
from fogmode_core.models import Observation, UncertaintyResult, WeatherReading
from fogmode_core.time_utils import add_minutes, fmt_utc, minutes_between, parse_utc


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def filter_glitch_observations(
    observations: list[Observation],
) -> tuple[list[Observation], list[Observation]]:
    """Tag single uncorroborated jumps (upward OR downward) as suspect_spike.

    Returns (annotated_all, accepted_valid).
    """
    annotated: list[Observation] = []
    accepted: list[Observation] = []
    corroborated_indices: set[int] = set()

    for idx, obs in enumerate(observations):
        if obs.cancelled or idx in corroborated_indices or len(accepted) < 2:
            clean = Observation(
                train_key=obs.train_key,
                observed_at_utc=obs.observed_at_utc,
                delay_min=obs.delay_min,
                platform=obs.platform,
                cancelled=obs.cancelled,
                provider=obs.provider,
                is_simulated=obs.is_simulated,
                fog_visibility_m=obs.fog_visibility_m,
                fog_source=obs.fog_source,
                suspect_spike=False,
            )
            annotated.append(clean)
            accepted.append(clean)
            continue

        ref = statistics.median(o.delay_min for o in accepted[-3:])
        delta = obs.delay_min - ref
        if abs(delta) > GLITCH_JUMP_THRESHOLD_MIN:
            corroborated = False
            if idx + 1 < len(observations):
                nxt = observations[idx + 1]
                nxt_delta = nxt.delay_min - ref
                if (
                    not nxt.cancelled
                    and abs(nxt_delta) > GLITCH_CORROBORATE_THRESHOLD_MIN
                    and (nxt_delta * delta) > 0
                ):
                    corroborated = True
                    corroborated_indices.add(idx + 1)

            if corroborated:
                clean = Observation(
                    train_key=obs.train_key,
                    observed_at_utc=obs.observed_at_utc,
                    delay_min=obs.delay_min,
                    platform=obs.platform,
                    cancelled=obs.cancelled,
                    provider=obs.provider,
                    is_simulated=obs.is_simulated,
                    fog_visibility_m=obs.fog_visibility_m,
                    fog_source=obs.fog_source,
                    suspect_spike=False,
                )
                annotated.append(clean)
                accepted.append(clean)
            else:
                flagged = Observation(
                    train_key=obs.train_key,
                    observed_at_utc=obs.observed_at_utc,
                    delay_min=obs.delay_min,
                    platform=obs.platform,
                    cancelled=obs.cancelled,
                    provider=obs.provider,
                    is_simulated=obs.is_simulated,
                    fog_visibility_m=obs.fog_visibility_m,
                    fog_source=obs.fog_source,
                    suspect_spike=True,
                )
                annotated.append(flagged)
        else:
            clean = Observation(
                train_key=obs.train_key,
                observed_at_utc=obs.observed_at_utc,
                delay_min=obs.delay_min,
                platform=obs.platform,
                cancelled=obs.cancelled,
                provider=obs.provider,
                is_simulated=obs.is_simulated,
                fog_visibility_m=obs.fog_visibility_m,
                fog_source=obs.fog_source,
                suspect_spike=False,
            )
            annotated.append(clean)
            accepted.append(clean)

    return annotated, accepted


def compute_uncertainty(
    observations: list[Observation],
    sched_arr_utc: datetime,
    now_utc: datetime,
    weather: WeatherReading,
) -> UncertaintyResult:
    """Compute arrival delay mean, fog-scaled sigma, drift projection, and data quality."""
    eligible = [o for o in observations if parse_utc(o.observed_at_utc) <= now_utc]
    eligible.sort(key=lambda o: parse_utc(o.observed_at_utc))

    if not eligible:
        return UncertaintyResult(
            mu_delay_min=0.0,
            mu_arr_utc=fmt_utc(sched_arr_utc),
            sigma_arr_min=0.0,
            age_min=None,
            drift_slope_per_min=0.0,
            drift_proj_min=0.0,
            data_quality="NO_DATA",
            suspect_spike=False,
            last_valid_obs_utc=None,
            last_raw_obs_utc=None,
            last_valid_platform=None,
            any_cancelled=False,
            fog_factor=weather.fog_factor,
            fog_label=weather.fog_label,
        )

    annotated, accepted = filter_glitch_observations(eligible)
    last_raw = annotated[-1]
    last_valid = accepted[-1] if accepted else annotated[-1]
    suspect_active = last_raw.suspect_spike
    any_cancelled = any(o.cancelled for o in accepted)

    last_valid_dt = parse_utc(last_valid.observed_at_utc)
    age_min = max(0.0, minutes_between(now_utc, last_valid_dt))

    drift_slope = 0.0
    if len(accepted) >= 2:
        prev_obs, cur_obs = accepted[-2], accepted[-1]
        dt_min = minutes_between(
            parse_utc(cur_obs.observed_at_utc),
            parse_utc(prev_obs.observed_at_utc),
        )
        if dt_min >= 1.0:
            raw_slope = (cur_obs.delay_min - prev_obs.delay_min) / dt_min
            drift_slope = _clamp(raw_slope, DRIFT_MIN_SLOPE, DRIFT_MAX_SLOPE)

    horizon = min(age_min, DRIFT_MAX_HORIZON_MIN)
    drift_proj = _clamp(drift_slope * horizon, DRIFT_PROJ_MIN, DRIFT_PROJ_MAX)
    mu_delay = last_valid.delay_min + drift_proj
    mu_arr = add_minutes(sched_arr_utc, mu_delay)

    sigma_suspect = SIGMA_SUSPECT_SPIKE_MIN if suspect_active else 0.0
    sigma_arr = math.sqrt(
        SIGMA_BASE_MIN**2
        + (K_AGE_SIGMA_PER_MIN * weather.fog_factor * age_min) ** 2
        + sigma_suspect**2
    )

    if suspect_active:
        data_quality = "SUSPECT_SPIKE"
    elif age_min <= FRESH_MAX_AGE_MIN:
        data_quality = "LIVE_FRESH"
    elif age_min <= AGING_MAX_AGE_MIN:
        data_quality = "AGING"
    elif age_min <= PATCHY_MAX_AGE_MIN:
        data_quality = "PATCHY_GAP"
    else:
        data_quality = "DARK"

    last_valid_platform: int | None = None
    for obs in reversed(accepted):
        if obs.platform is not None:
            last_valid_platform = obs.platform
            break

    return UncertaintyResult(
        mu_delay_min=round(mu_delay, 2),
        mu_arr_utc=fmt_utc(mu_arr),
        sigma_arr_min=round(sigma_arr, 2),
        age_min=round(age_min, 1),
        drift_slope_per_min=round(drift_slope, 4),
        drift_proj_min=round(drift_proj, 2),
        data_quality=data_quality,
        suspect_spike=suspect_active,
        last_valid_obs_utc=last_valid.observed_at_utc,
        last_raw_obs_utc=last_raw.observed_at_utc,
        last_valid_platform=last_valid_platform,
        any_cancelled=any_cancelled,
        fog_factor=weather.fog_factor,
        fog_label=weather.fog_label,
    )
