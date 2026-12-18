"""Tests for uncertainty envelope, glitch filtering, drift clamping, and fog scaling."""

from __future__ import annotations

from fogmode_core.models import Observation
from fogmode_core.time_utils import add_minutes, fmt_utc, parse_utc
from fogmode_core.uncertainty import compute_uncertainty


def _obs(base, offset_min: float, delay_min: float, pf: int = 4, cancelled: bool = False):
    return Observation(
        train_key="12420S#2026-12-19#t",
        observed_at_utc=fmt_utc(add_minutes(base, offset_min)),
        delay_min=delay_min,
        platform=pf,
        cancelled=cancelled,
        provider="replay-sim",
        is_simulated=True,
    )


def test_empty_observations_no_data(dense_fog):
    sched = parse_utc("2026-12-19T23:00:00Z")
    res = compute_uncertainty([], sched, sched, dense_fog)
    assert res.data_quality == "NO_DATA"
    assert res.age_min is None
    assert res.mu_delay_min == 0.0


def test_data_quality_age_bands(clear_weather):
    sched = parse_utc("2026-12-19T23:00:00Z")
    obs = [_obs(sched, -30, 10.0)]
    assert (
        compute_uncertainty(obs, sched, add_minutes(sched, -27), clear_weather).data_quality
        == "LIVE_FRESH"
    )
    assert (
        compute_uncertainty(obs, sched, add_minutes(sched, -18), clear_weather).data_quality
        == "AGING"
    )
    assert (
        compute_uncertainty(obs, sched, add_minutes(sched, -10), clear_weather).data_quality
        == "PATCHY_GAP"
    )
    assert (
        compute_uncertainty(obs, sched, add_minutes(sched, 5), clear_weather).data_quality
        == "DARK"
    )


def test_single_upward_and_downward_glitches_flagged(dense_fog):
    sched = parse_utc("2026-12-19T23:00:00Z")
    up_obs = [_obs(sched, -30, 10), _obs(sched, -20, 12), _obs(sched, -15, 52)]
    res_up = compute_uncertainty(up_obs, sched, add_minutes(sched, -15), dense_fog)
    assert res_up.suspect_spike is True
    assert res_up.data_quality == "SUSPECT_SPIKE"
    assert res_up.mu_delay_min < 20.0
    assert res_up.sigma_arr_min >= 10.0

    down_obs = [_obs(sched, -30, 45), _obs(sched, -20, 46), _obs(sched, -15, 5)]
    res_down = compute_uncertainty(down_obs, sched, add_minutes(sched, -15), dense_fog)
    assert res_down.suspect_spike is True
    assert res_down.data_quality == "SUSPECT_SPIKE"
    assert res_down.mu_delay_min > 40.0


def test_corroborated_jump_accepted(dense_fog):
    sched = parse_utc("2026-12-19T23:00:00Z")
    obs = [_obs(sched, -30, 10), _obs(sched, -20, 12), _obs(sched, -15, 52), _obs(sched, -10, 50)]
    res = compute_uncertainty(obs, sched, add_minutes(sched, -10), dense_fog)
    assert res.suspect_spike is False
    assert res.data_quality == "LIVE_FRESH"
    assert res.mu_delay_min == 50.0


def test_drift_clamped_and_dense_fog_widens_sigma(dense_fog, clear_weather):
    sched = parse_utc("2026-12-19T23:00:00Z")
    obs = [_obs(sched, -2, 25), _obs(sched, 6, 37)]
    res_fog = compute_uncertainty(obs, sched, add_minutes(sched, 26), dense_fog)
    res_clr = compute_uncertainty(obs, sched, add_minutes(sched, 26), clear_weather)
    assert res_fog.drift_slope_per_min == 0.35
    assert res_fog.drift_proj_min == 7.0
    assert res_fog.sigma_arr_min > res_clr.sigma_arr_min
    assert res_fog.data_quality == "PATCHY_GAP"
