"""Tests for closed-form P(miss), cancellation, NO_DATA, and conservative Leg-2 credit."""

from __future__ import annotations

import pytest
from fogmode_core.models import Observation
from fogmode_core.platforms import compute_transfer
from fogmode_core.risk import compute_risk, norm_cdf
from fogmode_core.time_utils import add_minutes, fmt_utc, parse_utc
from fogmode_core.uncertainty import compute_uncertainty


def test_norm_cdf_symmetry():
    assert norm_cdf(0.0) == pytest.approx(0.5, abs=1e-6)
    assert norm_cdf(-3.0) < 0.002
    assert norm_cdf(3.0) > 0.998


def test_no_data_and_cancellation(hero_legs, cnb, dense_fog):
    leg1, leg2 = hero_legs
    sched = parse_utc(leg1.sched_arr_utc)
    xfer = compute_transfer(cnb, 4, 5, "heavy_winter_luggage", 0, dense_fog)

    empty_unc = compute_uncertainty([], sched, sched, dense_fog)
    unk = compute_risk(leg1, leg2, empty_unc, xfer, dense_fog, sched)
    assert unk.status == "UNKNOWN"
    assert unk.buffer_p50_min is None

    canc_obs = [
        Observation(
            train_key="k",
            observed_at_utc=fmt_utc(add_minutes(sched, -20)),
            delay_min=0.0,
            platform=4,
            cancelled=True,
            provider="replay-sim",
            is_simulated=True,
        )
    ]
    canc_unc = compute_uncertainty(canc_obs, sched, add_minutes(sched, -18), dense_fog)
    missed = compute_risk(leg1, leg2, canc_unc, xfer, dense_fog, add_minutes(sched, -18))
    assert missed.status == "MISSED"
    assert missed.p_miss == 1.0


def test_leg2_delay_credit_capped_and_requires_fresh(hero_legs, cnb, clear_weather):
    leg1, leg2 = hero_legs
    sched = parse_utc(leg1.sched_arr_utc)
    l1_obs = [
        Observation("k1", fmt_utc(add_minutes(sched, -10)), 30.0, 4, False, "replay-sim", True)
    ]
    l2_fresh_big = [
        Observation("k2", fmt_utc(add_minutes(sched, -10)), 80.0, 5, False, "replay-sim", True)
    ]
    l2_stale = [
        Observation("k2", fmt_utc(add_minutes(sched, -25)), 80.0, 5, False, "replay-sim", True)
    ]
    now = add_minutes(sched, -8)
    unc = compute_uncertainty(l1_obs, sched, now, clear_weather)
    xfer = compute_transfer(cnb, 4, 5, "solo_light", 0, clear_weather)

    fresh_res = compute_risk(
        leg1, leg2, unc, xfer, clear_weather, now, leg2_observations=l2_fresh_big
    )
    stale_res = compute_risk(leg1, leg2, unc, xfer, clear_weather, now, leg2_observations=l2_stale)
    assert fresh_res.leg2_delay_credited_min == 30.0  # 50% of 80 capped at 30
    assert fresh_res.leg2_delay_note is not None
    assert stale_res.leg2_delay_credited_min == 0.0
    assert fresh_res.buffer_p10_min < fresh_res.buffer_p50_min < fresh_res.buffer_p90_min
