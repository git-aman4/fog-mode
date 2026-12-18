"""Tests for fog-aware onward alternatives search and ranking."""

from __future__ import annotations

from fogmode_core.alternatives import find_alternatives
from fogmode_core.models import Observation
from fogmode_core.time_utils import add_minutes, fmt_utc, parse_utc
from fogmode_core.uncertainty import compute_uncertainty


def test_alternatives_find_and_tag_fog_night_backups(catalog, hero_legs, cnb, dense_fog):
    leg1, leg2 = hero_legs
    sched = parse_utc(leg1.sched_arr_utc)
    obs = [Observation("k", fmt_utc(add_minutes(sched, 30)), 36.0, 4, False, "replay-sim", True)]
    unc = compute_uncertainty(obs, sched, add_minutes(sched, 30), dense_fog)

    alts = find_alternatives(
        catalog=catalog,
        leg1=leg1,
        current_leg2=leg2,
        interchange=cnb,
        destination_code="BSB",
        uncertainty=unc,
        pf_arr=4,
        profile="heavy_winter_luggage",
        extra_cushion_min=0,
        weather=dense_fog,
    )
    train_nos = {a.train_no for a in alts}
    assert "12562S" in train_nos
    assert "12382S" in train_nos
    assert "12560S" not in train_nos  # excludes current Leg 2

    by_no = {a.train_no: a for a in alts}
    assert by_no["12562S"].p_catch > 0.95
    assert by_no["14114S"].tight is True  # 05:24 IST tight FASTEST option!
    assert by_no["14114S"].tag == "FASTEST"
    assert by_no["12562S"].tag == "BEST_OPTION"
    assert by_no["12382S"].tag == "SAFEST"


def test_cancelled_alternative_excluded(catalog, hero_legs, cnb, dense_fog):
    leg1, leg2 = hero_legs
    sched = parse_utc(leg1.sched_arr_utc)
    obs = [Observation("k", fmt_utc(add_minutes(sched, 30)), 36.0, 4, False, "replay-sim", True)]
    unc = compute_uncertainty(obs, sched, add_minutes(sched, 30), dense_fog)
    alts = find_alternatives(
        catalog=catalog,
        leg1=leg1,
        current_leg2=leg2,
        interchange=cnb,
        destination_code="BSB",
        uncertainty=unc,
        pf_arr=4,
        profile="heavy_winter_luggage",
        extra_cushion_min=0,
        weather=dense_fog,
        cancelled_trains={"12562S"},
    )
    assert all(a.train_no != "12562S" for a in alts)
