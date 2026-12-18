"""6-rule alert-gating state machine with hysteresis, blind-spot, and platform-shift logic."""

from __future__ import annotations

from datetime import datetime

from fogmode_core.constants import (
    ALERT_COOLDOWN_MIN,
    BAND_ESCALATION_THRESHOLDS,
    BAND_ORDER,
    BLIND_SPOT_MIN_PMISS,
    DECISION_LOG_MAX_ENTRIES,
    DECISION_WINDOW_SUPPRESS_WATCH_MIN,
    HYSTERESIS_DROP,
    RECOVERY_CONFIRM_PINGS,
)
from fogmode_core.models import AlertDecision, AlertState, RiskAssessment
from fogmode_core.time_utils import fmt_utc, minutes_between, parse_utc


def _severity_for_action(action: str) -> str:
    if action == "BLIND_SPOT":
        return "WARN"
    if action == "HIGH_RISK":
        return "HIGH"
    if action in ("CRITICAL", "MISSED", "PLATFORM_SHIFT_AT_RISK"):
        return "CRITICAL"
    if action == "RECOVERED":
        return "RECOVERY"
    return "INFO"


def _append_log(
    state: AlertState,
    ts_utc: str,
    tick: int | None,
    decision: AlertDecision,
    assessment: RiskAssessment,
    naive_action: str | None,
) -> tuple[dict, ...]:
    entry = {
        "ts_utc": ts_utc,
        "tick": tick,
        "action": decision.action,
        "send_sns": decision.send_sns,
        "band": decision.band,
        "p_miss": assessment.p_miss,
        "data_quality": assessment.uncertainty.data_quality,
        "reason": decision.reason,
        "naive_action": naive_action,
    }
    return (*state.decision_log, entry)[-DECISION_LOG_MAX_ENTRIES:]


def evaluate_gate(
    state: AlertState,
    assessment: RiskAssessment,
    now_utc: datetime,
    tick: int | None = None,
    naive_action: str | None = None,
) -> tuple[AlertState, AlertDecision]:
    """Evaluate exact 9-step priority order deciding whether to alert, suppress, or recover."""
    now_iso = fmt_utc(now_utc)
    cur_pf_arr = assessment.transfer.pf_arr
    cur_pf_dep = assessment.transfer.pf_dep

    # Carry forward last known platforms when current tick is silent so None != 4 never triggers!
    eff_pf_arr = cur_pf_arr if cur_pf_arr is not None else state.last_pf_arr
    eff_pf_dep = cur_pf_dep if cur_pf_dep is not None else state.last_pf_dep

    pf_changed = (
        eff_pf_arr is not None
        and state.last_pf_arr is not None
        and eff_pf_arr != state.last_pf_arr
    ) or (
        eff_pf_dep is not None
        and state.last_pf_dep is not None
        and eff_pf_dep != state.last_pf_dep
    )

    cooldown_active = False
    if state.last_alert_sent_at_utc is not None:
        elapsed = minutes_between(now_utc, parse_utc(state.last_alert_sent_at_utc))
        cooldown_active = elapsed < ALERT_COOLDOWN_MIN

    dq = assessment.uncertainty.data_quality
    status = assessment.status
    p_miss = assessment.p_miss

    last_band = state.last_band if state.last_band in BAND_ORDER else "SAFE"
    prev_idx = BAND_ORDER.index(last_band)
    last_alert_band = state.last_alert_band if state.last_alert_band in BAND_ORDER else "SAFE"
    last_alert_idx = BAND_ORDER.index(last_alert_band)

    new_last_band = last_band
    new_pending_lower = state.pending_lower_count
    new_last_sent = state.last_alert_sent_at_utc
    new_last_alert_band = state.last_alert_band
    new_blind_spot_sent = state.blind_spot_sent
    new_ever_alerted = state.ever_alerted

    # Rule 0: UNKNOWN (no data)
    if status == "UNKNOWN":
        decision = AlertDecision(
            action="NO_CHANGE",
            send_sns=False,
            event_type=None,
            severity="INFO",
            band=last_band,
            reason="No telemetry yet; holding previous state without assuming SAFE.",
            pf_changed=False,
        )
    # Rule 1: Glitch suppression
    elif dq == "SUSPECT_SPIKE":
        decision = AlertDecision(
            action="SUPPRESSED_NOISE",
            send_sns=False,
            event_type=None,
            severity="INFO",
            band=last_band,
            reason=(
                "Uncorroborated single-ping jump (>30m vs recent median); "
                f"widened sigma_arr to {assessment.uncertainty.sigma_arr_min:.1f}m and held SNS."
            ),
            pf_changed=False,
        )
    # Rule 4: Patchy silence escalation (BLIND_SPOT)
    elif dq in ("PATCHY_GAP", "DARK") and p_miss >= BLIND_SPOT_MIN_PMISS:
        if not state.blind_spot_sent or pf_changed:
            new_blind_spot_sent = True
            new_ever_alerted = True
            new_last_sent = now_iso
            new_last_band = status if BAND_ORDER.index(status) > prev_idx else last_band
            new_last_alert_band = new_last_band
            new_pending_lower = 0
            age = assessment.uncertainty.age_min or 0.0
            decision = AlertDecision(
                action="BLIND_SPOT",
                send_sns=True,
                event_type="BLIND_SPOT",
                severity="WARN",
                band=new_last_band,
                reason=(
                    f"No update for {age:.0f}m in {assessment.weather.fog_label}; "
                    f"miss risk estimated at {p_miss * 100:.0f}% — warning instead of going silent."
                ),
                pf_changed=pf_changed,
            )
        else:
            decision = AlertDecision(
                action="SUPPRESSED_COOLDOWN",
                send_sns=False,
                event_type=None,
                severity="INFO",
                band=last_band,
                reason="BLIND_SPOT already sent for current outage window.",
                pf_changed=False,
            )
    else:
        cand_idx = BAND_ORDER.index(status)

        # Rule 2a: Platform shift into/while at HIGH_RISK+ bypasses cooldown!
        if pf_changed and cand_idx >= 2 and cand_idx >= prev_idx:
            old_pf = (
                f"PF {state.last_pf_arr}->{state.last_pf_dep}"
                if state.last_pf_arr is not None or state.last_pf_dep is not None
                else "unknown"
            )
            new_pf = f"PF {eff_pf_arr}->{eff_pf_dep}"
            new_last_band = status
            new_last_alert_band = status
            new_pending_lower = 0
            new_blind_spot_sent = False
            new_ever_alerted = True
            new_last_sent = now_iso
            decision = AlertDecision(
                action="PLATFORM_SHIFT_AT_RISK",
                send_sns=True,
                event_type="PLATFORM_SHIFT_AT_RISK",
                severity="CRITICAL",
                band=status,
                reason=(
                    f"Platform shifted ({old_pf} -> {new_pf}), raising transfer to "
                    f"{assessment.transfer.p50_min:.1f}m and miss risk to {p_miss * 100:.0f}% "
                    "(cooldown bypassed)."
                ),
                pf_changed=True,
            )
        # Rule 2b: Risk escalation
        elif cand_idx > prev_idx:
            new_pending_lower = 0
            if status == "WATCH":
                new_last_band = "WATCH"
                decision = AlertDecision(
                    action="IN_APP_WATCH",
                    send_sns=False,
                    event_type=None,
                    severity="INFO",
                    band="WATCH",
                    reason=(
                        f"Miss risk crossed into WATCH ({p_miss * 100:.0f}%); "
                        "shown in-app without waking passenger via SNS."
                    ),
                    pf_changed=pf_changed,
                )
            elif (
                status == "HIGH_RISK"
                and assessment.decision_countdown_min is not None
                and assessment.decision_countdown_min > DECISION_WINDOW_SUPPRESS_WATCH_MIN
            ):
                new_last_band = status
                decision = AlertDecision(
                    action="IN_APP_WATCH",
                    send_sns=False,
                    event_type=None,
                    severity="INFO",
                    band=status,
                    reason=(
                        f"HIGH_RISK ({p_miss * 100:.0f}%), but backup cutoff is "
                        f"{assessment.decision_countdown_min:.0f}m away (>4h); kept in-app."
                    ),
                    pf_changed=pf_changed,
                )
            elif cooldown_active and cand_idx <= last_alert_idx:
                decision = AlertDecision(
                    action="SUPPRESSED_COOLDOWN",
                    send_sns=False,
                    event_type=None,
                    severity="INFO",
                    band=last_band,
                    reason=f"Within {ALERT_COOLDOWN_MIN:.0f}m cooldown for same/lower severity.",
                    pf_changed=pf_changed,
                )
            else:
                new_last_band = status
                new_last_alert_band = status
                new_blind_spot_sent = False
                new_ever_alerted = True
                new_last_sent = now_iso
                decision = AlertDecision(
                    action=status,
                    send_sns=True,
                    event_type=status,
                    severity=_severity_for_action(status),
                    band=status,
                    reason=(
                        f"Escalated {last_band} -> {status} ({p_miss * 100:.0f}% miss risk, "
                        f"buffer P50 {assessment.buffer_p50_min:+.1f}m)."
                    ),
                    pf_changed=pf_changed,
                )
        # Rule 6: De-escalation / confirmed recovery with hysteresis
        elif cand_idx < prev_idx:
            drop_ceiling = BAND_ESCALATION_THRESHOLDS[last_band] - HYSTERESIS_DROP
            if dq == "LIVE_FRESH" and p_miss < drop_ceiling:
                new_pending_lower = state.pending_lower_count + 1
                if new_pending_lower >= RECOVERY_CONFIRM_PINGS:
                    new_last_band = status
                    new_pending_lower = 0
                    new_blind_spot_sent = False
                    if status == "SAFE" and state.ever_alerted:
                        new_ever_alerted = False
                        new_last_alert_band = "SAFE"
                        new_last_sent = now_iso
                        decision = AlertDecision(
                            action="RECOVERED",
                            send_sns=True,
                            event_type="RECOVERED",
                            severity="RECOVERY",
                            band="SAFE",
                            reason=(
                                f"{RECOVERY_CONFIRM_PINGS} consecutive fresh pings confirmed "
                                f"recovery ({p_miss * 100:.0f}% miss risk); connection is SAFE."
                            ),
                            pf_changed=pf_changed,
                        )
                    else:
                        decision = AlertDecision(
                            action="NO_CHANGE",
                            send_sns=False,
                            event_type=None,
                            severity="INFO",
                            band=status,
                            reason=(
                                f"De-escalated {last_band} -> {status} after "
                                f"{RECOVERY_CONFIRM_PINGS} confirmed fresh pings."
                            ),
                            pf_changed=pf_changed,
                        )
                else:
                    decision = AlertDecision(
                        action="SUPPRESSED_HYSTERESIS",
                        send_sns=False,
                        event_type=None,
                        severity="INFO",
                        band=last_band,
                        reason=(
                            f"{new_pending_lower} of {RECOVERY_CONFIRM_PINGS} fresh recovery pings "
                            f"received ({p_miss * 100:.0f}%); holding {last_band}."
                        ),
                        pf_changed=pf_changed,
                    )
            else:
                new_pending_lower = 0
                decision = AlertDecision(
                    action="SUPPRESSED_HYSTERESIS",
                    send_sns=False,
                    event_type=None,
                    severity="INFO",
                    band=last_band,
                    reason=(
                        f"Risk ({p_miss * 100:.0f}%) inside hysteresis band "
                        f"(needs <{max(0.0, drop_ceiling) * 100:.0f}% fresh) — holding {last_band}."
                    ),
                    pf_changed=pf_changed,
                )
        # Rule 3: Same band
        else:
            new_pending_lower = 0
            if cooldown_active and state.ever_alerted:
                decision = AlertDecision(
                    action="SUPPRESSED_COOLDOWN",
                    send_sns=False,
                    event_type=None,
                    severity="INFO",
                    band=last_band,
                    reason=(
                        f"Holding {last_band}; within {ALERT_COOLDOWN_MIN:.0f}m cooldown window."
                    ),
                    pf_changed=pf_changed,
                )
            else:
                decision = AlertDecision(
                    action="NO_CHANGE",
                    send_sns=False,
                    event_type=None,
                    severity="INFO",
                    band=last_band,
                    reason=f"Remains {last_band} ({p_miss * 100:.0f}% miss risk).",
                    pf_changed=pf_changed,
                )

    next_log = _append_log(state, now_iso, tick, decision, assessment, naive_action)
    next_state = AlertState(
        journey_id=state.journey_id,
        connection_index=state.connection_index,
        last_band=new_last_band,
        pending_lower_count=new_pending_lower,
        last_alert_sent_at_utc=new_last_sent,
        last_alert_band=new_last_alert_band,
        last_pf_arr=eff_pf_arr,
        last_pf_dep=eff_pf_dep,
        blind_spot_sent=new_blind_spot_sent,
        ever_alerted=new_ever_alerted,
        decision_log=next_log,
    )
    return next_state, decision


def reset_state_for_applied_alternative(
    state: AlertState,
    new_pf_dep: int | None,
    now_utc: datetime,
    new_train_no: str,
    new_p_miss: float,
) -> AlertState:
    """Reset alert state after user intentionally switches Leg 2 so PF change never false-alarms."""
    now_iso = fmt_utc(now_utc)
    entry = {
        "ts_utc": now_iso,
        "tick": None,
        "action": "ALTERNATIVE_APPLIED",
        "send_sns": False,
        "band": "SAFE" if new_p_miss < 0.20 else "WATCH",
        "p_miss": new_p_miss,
        "data_quality": "LIVE_FRESH",
        "reason": (
            f"Switched Leg 2 to {new_train_no} (PF {new_pf_dep or '?'}); reset tracking state."
        ),
        "naive_action": None,
    }
    return AlertState(
        journey_id=state.journey_id,
        connection_index=state.connection_index,
        last_band="SAFE" if new_p_miss < 0.20 else "WATCH",
        pending_lower_count=0,
        last_alert_sent_at_utc=None,
        last_alert_band="SAFE",
        last_pf_arr=state.last_pf_arr,
        last_pf_dep=new_pf_dep,
        blind_spot_sent=False,
        ever_alerted=False,
        decision_log=(*state.decision_log, entry)[-DECISION_LOG_MAX_ENTRIES:],
    )
