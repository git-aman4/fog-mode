"""End-to-end verification of all 3 curated replay scenarios + Open-Meteo fallback."""

from __future__ import annotations

from fogmode_core.baseline import run_scenario_baseline_comparison
from fogmode_core.engine import evaluate_journey
from fogmode_core.gating import reset_state_for_applied_alternative
from fogmode_core.models import AlertState, Observation
from fogmode_core.time_utils import add_minutes, fmt_utc, parse_utc
from fogmode_core.weather import get_weather_for_station, weather_from_preset


def test_fog_night_full_replay_and_swap_to_safe(catalog):
    sc = catalog.get_scenario("fog_night")
    leg1 = catalog.build_leg_snapshot(
        sc.leg1_train_no, sc.origin, sc.interchange_station, "2026-12-19"
    )
    leg2 = catalog.build_leg_snapshot(
        sc.leg2_train_no, sc.interchange_station, sc.destination, "2026-12-19"
    )
    hub = catalog.get_station(sc.interchange_station)
    weather = weather_from_preset(hub.code, sc.fog_visibility_m, parse_utc(leg1.sched_arr_utc))

    comp = run_scenario_baseline_comparison(catalog, sc, leg1, leg2, hub, sc.destination, weather)
    by_tick = {t["tick"]: t for t in comp.ticks}

    assert by_tick[1]["fogmode_band"] == "SAFE"
    assert by_tick[3]["fogmode_action"] == "SUPPRESSED_NOISE"
    assert by_tick[3]["naive_action"] in ("NAIVE_ALERT", "NAIVE_MISSED")
    assert by_tick[6]["fogmode_action"] == "IN_APP_WATCH"
    assert by_tick[6]["fogmode_send_sns"] is False
    assert by_tick[7]["naive_action"] == "STALE_SILENT"
    assert by_tick[7]["fogmode_action"] == "BLIND_SPOT"
    assert by_tick[7]["fogmode_send_sns"] is True
    assert by_tick[8]["fogmode_action"] == "PLATFORM_SHIFT_AT_RISK"
    assert by_tick[8]["fogmode_send_sns"] is True
    assert by_tick[9]["fogmode_send_sns"] is False
    assert by_tick[10]["fogmode_send_sns"] is False

    assert comp.false_alarms_suppressed >= 1
    assert comp.blind_spots_caught == 1
    assert comp.platform_shifts_caught == 1

    # Switch to 12562S at Tick 8 -> SAFE (<10% miss risk)
    sched_arr = parse_utc(leg1.sched_arr_utc)
    obs = [
        Observation(
            train_key="12420S#2026-12-19#swap",
            observed_at_utc=fmt_utc(add_minutes(sched_arr, t.eval_rel_min)),
            delay_min=t.delay_min,
            platform=t.pf_arr,
            cancelled=False,
            provider="replay-sim",
            is_simulated=True,
        )
        for t in sc.ticks[:8]
        if t.emit_obs and t.delay_min is not None
    ]
    new_leg2 = catalog.build_leg_snapshot("12562S", "CNB", "BSB", "2026-12-19")
    eval_dt = add_minutes(sched_arr, sc.ticks[7].eval_rel_min)
    st = reset_state_for_applied_alternative(
        AlertState("swap"), new_leg2.scheduled_platform, eval_dt, "12562S", 0.01
    )
    post, _, _, dec = evaluate_journey(
        catalog, st, leg1, new_leg2, hub, "BSB", obs, [], sc.passenger_profile, 0, weather, eval_dt
    )
    assert post.status == "SAFE"
    assert post.p_miss < 0.10
    assert dec.send_sns is False


def test_clean_recovery_reaches_high_risk_then_recovers(catalog):
    sc = catalog.get_scenario("clean_recovery")
    leg1 = catalog.build_leg_snapshot(
        sc.leg1_train_no, sc.origin, sc.interchange_station, "2026-12-19"
    )
    leg2 = catalog.build_leg_snapshot(
        sc.leg2_train_no, sc.interchange_station, sc.destination, "2026-12-19"
    )
    hub = catalog.get_station(sc.interchange_station)
    weather = weather_from_preset(hub.code, sc.fog_visibility_m, parse_utc(leg1.sched_arr_utc))

    comp = run_scenario_baseline_comparison(catalog, sc, leg1, leg2, hub, sc.destination, weather)
    by_tick = {t["tick"]: t for t in comp.ticks}
    assert by_tick[3]["fogmode_action"] == "HIGH_RISK"
    assert by_tick[3]["fogmode_send_sns"] is True
    assert by_tick[4]["fogmode_action"] == "SUPPRESSED_COOLDOWN"
    assert by_tick[5]["fogmode_action"] == "SUPPRESSED_HYSTERESIS"
    assert by_tick[6]["fogmode_action"] == "RECOVERED"
    assert by_tick[6]["fogmode_send_sns"] is True


def test_accessibility_shift_flips_safe_to_high_risk(catalog):
    sc = catalog.get_scenario("accessibility_shift")
    leg1 = catalog.build_leg_snapshot(
        sc.leg1_train_no, sc.origin, sc.interchange_station, "2026-12-19"
    )
    leg2 = catalog.build_leg_snapshot(
        sc.leg2_train_no, sc.interchange_station, sc.destination, "2026-12-19"
    )
    hub = catalog.get_station(sc.interchange_station)
    weather = weather_from_preset(hub.code, sc.fog_visibility_m, parse_utc(leg1.sched_arr_utc))

    comp = run_scenario_baseline_comparison(catalog, sc, leg1, leg2, hub, sc.destination, weather)
    by_tick = {t["tick"]: t for t in comp.ticks}
    assert by_tick[2]["fogmode_band"] == "SAFE"
    assert by_tick[3]["fogmode_band"] == "HIGH_RISK"
    assert by_tick[3]["fogmode_action"] == "PLATFORM_SHIFT_AT_RISK"


def test_weather_open_meteo_cache_and_fallback(cnb):
    calls = 0

    def fake_get(url: str, timeout: float):
        nonlocal calls
        calls += 1
        assert "open-meteo.com" in url
        return {"current": {"visibility": 150.0, "weather_code": 48}}

    cache: dict[str, dict] = {}
    t0 = parse_utc("2026-12-19T23:00:00Z")
    def cache_put(d: dict) -> None:
        cache[d["station_code"]] = d

    r1 = get_weather_for_station(cnb, t0, cache.get, cache_put, http_get=fake_get)
    r2 = get_weather_for_station(
        cnb, add_minutes(t0, 10), cache.get, cache_put, http_get=fake_get
    )
    assert r1.fog_label == "DENSE_FOG"
    assert r1.source == "open-meteo"
    assert r2.fog_label == "DENSE_FOG"
    assert calls == 1

    def boom(url: str, timeout: float):
        raise OSError("network unreachable")

    fallback = get_weather_for_station(cnb, t0, http_get=boom)
    assert fallback.source == "default-clear"
    assert fallback.fog_label == "CLEAR"


def test_mumbai_dadar_rush_and_harbour_link(catalog):
    sc = catalog.get_scenario("mumbai_dadar_rush")
    leg1 = catalog.build_leg_snapshot(
        sc.leg1_train_no, sc.origin, sc.interchange_station, "2026-12-19"
    )
    leg2 = catalog.build_leg_snapshot(
        sc.leg2_train_no, sc.interchange_station, sc.destination, "2026-12-19"
    )
    hub = catalog.get_station("DDR")
    weather = weather_from_preset(hub.code, sc.fog_visibility_m, parse_utc(leg1.sched_arr_utc))

    comp = run_scenario_baseline_comparison(catalog, sc, leg1, leg2, hub, sc.destination, weather)
    by_tick = {t["tick"]: t for t in comp.ticks}
    assert by_tick[1]["fogmode_band"] == "SAFE"
    assert by_tick[3]["fogmode_action"] == "SUPPRESSED_NOISE"
    assert by_tick[6]["fogmode_action"] == "BLIND_SPOT"
    assert by_tick[6]["fogmode_send_sns"] is True
    assert by_tick[7]["fogmode_action"] == "PLATFORM_SHIFT_AT_RISK"
    assert by_tick[7]["fogmode_send_sns"] is True
    assert by_tick[8]["fogmode_send_sns"] is False

    hb_sc = catalog.get_scenario("mumbai_harbour_link")
    hb_l1 = catalog.build_leg_snapshot(
        hb_sc.leg1_train_no, hb_sc.origin, hb_sc.interchange_station, "2026-12-19"
    )
    hb_l2 = catalog.build_leg_snapshot(
        hb_sc.leg2_train_no, hb_sc.interchange_station, hb_sc.destination, "2026-12-19"
    )
    csmt = catalog.get_station("CSMT")
    hb_w = weather_from_preset(csmt.code, hb_sc.fog_visibility_m, parse_utc(hb_l1.sched_arr_utc))
    hb_comp = run_scenario_baseline_comparison(
        catalog, hb_sc, hb_l1, hb_l2, csmt, hb_sc.destination, hb_w
    )
    assert hb_comp.ticks[-1]["fogmode_pmiss"] > 0.50
    assert hb_comp.ticks[-1]["top_alt_train_no"] in ("HB98021S", "HB98027S")
