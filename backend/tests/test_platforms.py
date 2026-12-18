"""Tests for station platform-change transfer model, mobility, fog add-on, and elevators."""

from __future__ import annotations

import pytest
from fogmode_core.platforms import compute_transfer


def test_platform_relations_and_fog_addon(cnb, clear_weather, dense_fog):
    same_pf = compute_transfer(cnb, 4, 4, "solo_light", 0, clear_weather)
    assert same_pf.relation == "SAME_PLATFORM"
    assert same_pf.mu_xfer_min == 2.5

    same_isl = compute_transfer(cnb, 4, 5, "solo_light", 0, clear_weather)
    assert same_isl.relation == "SAME_ISLAND"
    assert same_isl.mu_xfer_min == 4.5

    same_isl_fog = compute_transfer(cnb, 4, 5, "heavy_winter_luggage", 0, dense_fog)
    assert same_isl_fog.fob_addon_min == 2.0  # 50% of 4.0m dense fog addon
    assert same_isl_fog.mu_xfer_min == pytest.approx(8.08, abs=0.01)

    adj_fob = compute_transfer(cnb, 4, 7, "solo_light", 0, clear_weather)
    assert adj_fob.relation == "CROSS_FOB"
    assert adj_fob.mu_xfer_min == 8.5

    far_fob = compute_transfer(cnb, 4, 10, "heavy_winter_luggage", 0, dense_fog)
    assert far_fob.relation == "FAR_CROSS_FOB"
    assert far_fob.fob_addon_min == 4.0  # 100% FOB add-on
    assert far_fob.mu_xfer_min == pytest.approx(21.55, abs=0.01)


def test_unknown_platform_widens_sigma(cnb, clear_weather):
    unk = compute_transfer(cnb, None, 5, "solo_light", 0, clear_weather)
    assert unk.relation == "UNKNOWN"
    assert unk.sigma_xfer_min == 5.5
    assert unk.p90_min > unk.p50_min


def test_mobility_and_no_elevator_penalty(tdl, cnb, clear_weather):
    solo = compute_transfer(cnb, 1, 10, "solo_light", 0, clear_weather)
    elderly_cnb = compute_transfer(cnb, 1, 10, "elderly_wheelchair", 0, clear_weather)
    elderly_tdl = compute_transfer(tdl, 1, 7, "elderly_wheelchair", 0, clear_weather)
    assert elderly_cnb.mu_xfer_min > solo.mu_xfer_min
    assert elderly_cnb.elevator_penalty_min == 0.0
    assert elderly_tdl.elevator_penalty_min == 5.0


def test_invalid_profile_raises(cnb, clear_weather):
    with pytest.raises(ValueError, match="Unknown passenger_profile"):
        compute_transfer(cnb, 4, 5, "jetpack", 0, clear_weather)
