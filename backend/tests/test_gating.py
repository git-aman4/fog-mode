"""Tests for all 6 alert-gating rules, hysteresis, silent tick guard, and PF shift bypass."""

from __future__ import annotations

from fogmode_core.gating import evaluate_gate, reset_state_for_applied_alternative
from fogmode_core.models import (
    AlertState,
    RiskAssessment,
    TransferResult,
    UncertaintyResult,
    WeatherReading,
)
from fogmode_core.time_utils import add_minutes, fmt_utc, parse_utc


def _make_assessment(
    ts_utc: str,
    status: str,
    p_miss: float,
    dq: str = "LIVE_FRESH",
    pf_arr: int | None = 4,
    pf_dep: int | None = 5,
    age_min: float = 2.0,
    countdown: float | None = 60.0,
) -> RiskAssessment:
    weather = WeatherReading("CNB", 180.0, 48, 2.0, "DENSE_FOG", 4.0, "scenario-preset", ts_utc)
    unc = UncertaintyResult(
        mu_delay_min=30.0,
        mu_arr_utc=ts_utc,
        sigma_arr_min=10.0 if dq == "SUSPECT_SPIKE" else 4.0,
        age_min=age_min,
        drift_slope_per_min=0.0,
        drift_proj_min=0.0,
        data_quality=dq,
        suspect_spike=(dq == "SUSPECT_SPIKE"),
        last_valid_obs_utc=ts_utc,
        last_raw_obs_utc=ts_utc,
        last_valid_platform=pf_arr,
        any_cancelled=False,
        fog_factor=2.0,
        fog_label="DENSE_FOG",
    )
    xfer = TransferResult(
        pf_arr=pf_arr,
        pf_dep=pf_dep,
        relation="SAME_ISLAND",
        island_gap=0,
        base_min=4.5,
        mobility_mult=1.0,
        fob_addon_min=2.0,
        elevator_penalty_min=0.0,
        extra_cushion_min=0,
        mu_xfer_min=6.5,
        sigma_xfer_min=1.5,
        p50_min=6.5,
        p90_min=8.4,
        explanation="test",
    )
    return RiskAssessment(
        status=status,
        p_miss=p_miss,
        buffer_p10_min=-5.0,
        buffer_p50_min=0.0,
        buffer_p90_min=5.0,
        leg2_delay_raw_min=None,
        leg2_delay_credited_min=0.0,
        leg2_delay_note=None,
        decision_countdown_min=countdown,
        explanation="test",
        uncertainty=unc,
        transfer=xfer,
        weather=weather,
        evaluated_at_utc=ts_utc,
    )


def test_glitch_suppressed_and_silent_none_platform_not_shift():
    t0 = parse_utc("2026-12-19T22:30:00Z")
    st = AlertState(journey_id="j1", last_pf_arr=4, last_pf_dep=5)
    st, d1 = evaluate_gate(st, _make_assessment(fmt_utc(t0), "SAFE", 0.05, "SUSPECT_SPIKE"), t0, 1)
    assert d1.action == "SUPPRESSED_NOISE"
    assert d1.send_sns is False

    # Silent tick with pf_arr=None must carry forward 4 and NOT fire PLATFORM_SHIFT_AT_RISK
    t1 = add_minutes(t0, 20)
    st, d2 = evaluate_gate(
        st,
        _make_assessment(
            fmt_utc(t1), "HIGH_RISK", 0.60, "PATCHY_GAP", pf_arr=None, pf_dep=5, age_min=20
        ),
        t1,
        2,
    )
    assert d2.action == "BLIND_SPOT"
    assert d2.send_sns is True
    assert d2.pf_changed is False
    assert st.last_pf_arr == 4


def test_pf_shift_bypasses_cooldown_and_updates_last_alert_band():
    t0 = parse_utc("2026-12-19T22:30:00Z")
    st = AlertState(journey_id="j1", last_pf_arr=4, last_pf_dep=5)
    st, d1 = evaluate_gate(st, _make_assessment(fmt_utc(t0), "HIGH_RISK", 0.55), t0, 1)
    assert d1.action == "HIGH_RISK"
    assert d1.send_sns is True

    # 3 minutes later (inside 15m cooldown), same band is suppressed
    t1 = add_minutes(t0, 3)
    st, d2 = evaluate_gate(st, _make_assessment(fmt_utc(t1), "HIGH_RISK", 0.58), t1, 2)
    assert d2.action == "SUPPRESSED_COOLDOWN"

    # 6 minutes later, PF shifts 5 -> 10: MUST bypass cooldown and update last_alert_band
    t2 = add_minutes(t0, 6)
    st, d3 = evaluate_gate(st, _make_assessment(fmt_utc(t2), "CRITICAL", 0.85, pf_dep=10), t2, 3)
    assert d3.action == "PLATFORM_SHIFT_AT_RISK"
    assert d3.send_sns is True
    assert st.last_alert_band == "CRITICAL"


def test_decision_window_keeps_distant_high_risk_in_app():
    t0 = parse_utc("2026-12-19T18:00:00Z")
    st = AlertState(journey_id="j1")
    _, dec = evaluate_gate(
        st, _make_assessment(fmt_utc(t0), "HIGH_RISK", 0.52, countdown=300.0), t0, 1
    )
    assert dec.action == "IN_APP_WATCH"
    assert dec.send_sns is False


def test_two_ping_hysteresis_recovery_and_alternative_reset():
    t0 = parse_utc("2026-12-19T22:30:00Z")
    st = AlertState(journey_id="j1", last_pf_arr=4, last_pf_dep=5)
    st, _ = evaluate_gate(st, _make_assessment(fmt_utc(t0), "HIGH_RISK", 0.65), t0, 1)

    t1 = add_minutes(t0, 5)
    st, d1 = evaluate_gate(st, _make_assessment(fmt_utc(t1), "SAFE", 0.05), t1, 2)
    assert d1.action == "SUPPRESSED_HYSTERESIS"
    assert st.pending_lower_count == 1

    t2 = add_minutes(t0, 10)
    st, d2 = evaluate_gate(st, _make_assessment(fmt_utc(t2), "SAFE", 0.04), t2, 3)
    assert d2.action == "RECOVERED"
    assert d2.send_sns is True
    assert st.ever_alerted is False

    # Reset after alternative swap updates last_pf_dep so next eval never false-alarms
    st2 = reset_state_for_applied_alternative(
        st, new_pf_dep=2, now_utc=t2, new_train_no="12562S", new_p_miss=0.01
    )
    assert st2.last_pf_dep == 2
    assert st2.last_band == "SAFE"
