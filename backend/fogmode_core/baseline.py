"""Naive fixed-threshold baseline comparator (zero look-ahead bias!)."""

from __future__ import annotations

from datetime import datetime

from fogmode_core.catalog import Catalog
from fogmode_core.constants import (
    NAIVE_ALERT_BUFFER_MIN,
    NAIVE_FIXED_INTERCHANGE_MIN,
    NAIVE_STALE_CUTOFF_MIN,
)
from fogmode_core.engine import evaluate_journey
from fogmode_core.models import (
    AlertState,
    BaselineComparison,
    LegSnapshot,
    Observation,
    Scenario,
    Station,
    WeatherReading,
)
from fogmode_core.time_utils import add_minutes, fmt_utc, minutes_between, parse_utc


def compute_naive_tick(
    observations_prefix: list[Observation],
    leg1: LegSnapshot,
    leg2: LegSnapshot,
    now_utc: datetime,
) -> tuple[str, float | None]:
    """Fixed 15m transfer, binary 10m stale cutoff, no glitch filter, no hysteresis."""
    eligible = [o for o in observations_prefix if parse_utc(o.observed_at_utc) <= now_utc]
    eligible.sort(key=lambda o: parse_utc(o.observed_at_utc))
    if not eligible:
        return "NO_DATA", None
    last = eligible[-1]
    if last.cancelled:
        return "NAIVE_MISSED", None
    age = max(0.0, minutes_between(now_utc, parse_utc(last.observed_at_utc)))
    if age > NAIVE_STALE_CUTOFF_MIN:
        return "STALE_SILENT", None
    raw_gap = minutes_between(parse_utc(leg2.sched_dep_utc), parse_utc(leg1.sched_arr_utc))
    buf = round(raw_gap - last.delay_min - NAIVE_FIXED_INTERCHANGE_MIN, 1)
    if buf < 0:
        return "NAIVE_MISSED", buf
    if buf < NAIVE_ALERT_BUFFER_MIN:
        return "NAIVE_ALERT", buf
    return "NAIVE_QUIET", buf


def run_scenario_baseline_comparison(
    catalog: Catalog,
    scenario: Scenario,
    leg1: LegSnapshot,
    leg2: LegSnapshot,
    interchange: Station,
    destination_code: str,
    weather: WeatherReading,
    up_to_tick: int | None = None,
    journey_id: str = "baseline",
) -> BaselineComparison:
    """Replay prefix slices through BOTH Fog Mode and Naive to prevent look-ahead leakage."""
    sched_arr = parse_utc(leg1.sched_arr_utc)
    max_tick = len(scenario.ticks) if up_to_tick is None else min(up_to_tick, len(scenario.ticks))

    obs_history: list[Observation] = []
    state = AlertState(journey_id=journey_id)
    ticks_out: list[dict] = []

    naive_alerts = 0
    fog_alerts = 0
    fog_risk_alerts = 0
    false_suppressed = 0
    blind_spots = 0
    pf_shifts = 0
    first_risk_lead: float | None = None

    for scen_tick in scenario.ticks[:max_tick]:
        eval_dt = add_minutes(sched_arr, scen_tick.eval_rel_min)
        if scen_tick.emit_obs and scen_tick.delay_min is not None:
            obs_history.append(
                Observation(
                    train_key=f"{leg1.train_no}#{leg1.service_date}#{journey_id}",
                    observed_at_utc=fmt_utc(eval_dt),
                    delay_min=scen_tick.delay_min,
                    platform=scen_tick.pf_arr,
                    cancelled=scen_tick.cancelled,
                    provider="replay-sim",
                    is_simulated=True,
                    fog_visibility_m=scenario.fog_visibility_m,
                    fog_source="scenario-preset",
                )
            )
        prefix = list(obs_history)
        naive_action, naive_buf = compute_naive_tick(prefix, leg1, leg2, eval_dt)
        assessment, alts, next_state, decision = evaluate_journey(
            catalog=catalog,
            state=state,
            leg1=leg1,
            leg2=leg2,
            interchange=interchange,
            destination_code=destination_code,
            leg1_observations=prefix,
            leg2_observations=[],
            pf_dep_override=scen_tick.pf_dep,
            profile=scenario.passenger_profile,
            extra_cushion_min=scenario.extra_cushion_min,
            weather=weather,
            now_utc=eval_dt,
            tick=scen_tick.tick,
            naive_action=naive_action,
        )
        state = next_state

        if naive_action in ("NAIVE_ALERT", "NAIVE_MISSED"):
            naive_alerts += 1
        if decision.send_sns:
            fog_alerts += 1
            if decision.action != "RECOVERED":
                fog_risk_alerts += 1
                if first_risk_lead is None and assessment.decision_countdown_min is not None:
                    first_risk_lead = assessment.decision_countdown_min
        if naive_action in ("NAIVE_ALERT", "NAIVE_MISSED") and decision.action in (
            "SUPPRESSED_NOISE",
            "SUPPRESSED_HYSTERESIS",
            "SUPPRESSED_COOLDOWN",
        ):
            false_suppressed += 1
        if naive_action == "STALE_SILENT" and decision.action == "BLIND_SPOT":
            blind_spots += 1
        if decision.action == "PLATFORM_SHIFT_AT_RISK":
            pf_shifts += 1

        ticks_out.append(
            {
                "tick": scen_tick.tick,
                "ts_utc": fmt_utc(eval_dt),
                "delay_min": scen_tick.delay_min,
                "age_min": assessment.uncertainty.age_min,
                "pf_arr": assessment.transfer.pf_arr,
                "pf_dep": assessment.transfer.pf_dep,
                "fogmode_action": decision.action,
                "fogmode_send_sns": decision.send_sns,
                "fogmode_band": decision.band,
                "fogmode_pmiss": assessment.p_miss,
                "fogmode_reason": decision.reason,
                "data_quality": assessment.uncertainty.data_quality,
                "naive_action": naive_action,
                "naive_buffer_min": naive_buf,
                "note": scen_tick.note,
                "top_alt_train_no": alts[0].train_no if alts else None,
            }
        )

    return BaselineComparison(
        naive_alerts_sent=naive_alerts,
        fogmode_alerts_sent=fog_alerts,
        fogmode_risk_alerts_sent=fog_risk_alerts,
        false_alarms_suppressed=false_suppressed,
        blind_spots_caught=blind_spots,
        platform_shifts_caught=pf_shifts,
        lead_time_before_backup_min=first_risk_lead,
        ticks=tuple(ticks_out),
    )
