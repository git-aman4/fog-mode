"""Closed-form connection miss probability using pure stdlib math.erf."""

from __future__ import annotations

import math
from datetime import datetime

from fogmode_core.constants import (
    FRESH_MAX_AGE_MIN,
    LEG2_DELAY_CREDIT_FRACTION,
    LEG2_DELAY_CREDIT_MAX_MIN,
    PLATFORM_SHIFT_WARNING_DELTA,
    THRESH_CRITICAL,
    THRESH_HIGH_RISK,
    THRESH_MISSED,
    THRESH_WATCH,
)
from fogmode_core.models import (
    AlternativeOption,
    LegSnapshot,
    Observation,
    RiskAssessment,
    TransferResult,
    UncertaintyResult,
    WeatherReading,
)
from fogmode_core.time_utils import minutes_between, parse_utc

Z_90 = 1.2816


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def band_from_pmiss(p_miss: float) -> str:
    if p_miss >= THRESH_MISSED:
        return "MISSED"
    if p_miss >= THRESH_CRITICAL:
        return "CRITICAL"
    if p_miss >= THRESH_HIGH_RISK:
        return "HIGH_RISK"
    if p_miss >= THRESH_WATCH:
        return "WATCH"
    return "SAFE"


def _compute_pmiss(margin_mean: float, sigma_arr: float, sigma_xfer: float) -> float:
    sigma_total = max(0.5, math.sqrt(sigma_arr**2 + sigma_xfer**2))
    return round(max(0.0, min(1.0, norm_cdf(-margin_mean / sigma_total))), 4)


def compute_leg2_delay_credit(
    leg2_observations: list[Observation],
    now_utc: datetime,
) -> tuple[float | None, float, str | None, bool]:
    """Conservatively credit at most 50% (max 30m) of a fresh positive Leg-2 delay."""
    eligible = [o for o in leg2_observations if parse_utc(o.observed_at_utc) <= now_utc]
    eligible.sort(key=lambda o: parse_utc(o.observed_at_utc))
    if not eligible:
        return None, 0.0, None, False
    last = eligible[-1]
    if last.cancelled:
        return last.delay_min, 0.0, "Connecting train is cancelled.", True
    age = max(0.0, minutes_between(now_utc, parse_utc(last.observed_at_utc)))
    if age <= FRESH_MAX_AGE_MIN and last.delay_min > 0:
        credited = min(last.delay_min * LEG2_DELAY_CREDIT_FRACTION, LEG2_DELAY_CREDIT_MAX_MIN)
        note = (
            f"Credited +{credited:.0f}m of Leg 2's +{last.delay_min:.0f}m delay "
            "(50% conservative cap — never assume it stays late)."
        )
        return round(last.delay_min, 1), round(credited, 1), note, False
    return round(last.delay_min, 1), 0.0, None, False


def compute_decision_countdown_min(
    alternatives: list[AlternativeOption],
    now_utc: datetime,
) -> float | None:
    """Minutes remaining until the latest reliable (P(catch)>=0.85) backup train departs."""
    reliable = [a for a in alternatives if a.p_catch >= 0.85]
    if not reliable:
        return None
    latest = max(reliable, key=lambda a: parse_utc(a.dep_utc))
    return max(0.0, round(minutes_between(parse_utc(latest.dep_utc), now_utc), 1))


def compute_risk(
    leg1: LegSnapshot,
    leg2: LegSnapshot,
    uncertainty: UncertaintyResult,
    transfer: TransferResult,
    weather: WeatherReading,
    now_utc: datetime,
    leg2_observations: list[Observation] | None = None,
    alternatives: list[AlternativeOption] | None = None,
) -> RiskAssessment:
    """Compute full explainable risk assessment and platform-shift sensitivity."""
    leg2_obs = leg2_observations or []
    leg2_raw, leg2_credited, leg2_note, leg2_cancelled = compute_leg2_delay_credit(
        leg2_obs, now_utc
    )
    countdown = compute_decision_countdown_min(alternatives or [], now_utc)

    if uncertainty.any_cancelled or leg2_cancelled:
        who = (
            f"Leg 1 ({leg1.train_no})"
            if uncertainty.any_cancelled
            else f"Leg 2 ({leg2.train_no})"
        )
        return RiskAssessment(
            status="MISSED",
            p_miss=1.0,
            buffer_p10_min=None,
            buffer_p50_min=None,
            buffer_p90_min=None,
            leg2_delay_raw_min=leg2_raw,
            leg2_delay_credited_min=leg2_credited,
            leg2_delay_note=leg2_note,
            decision_countdown_min=countdown,
            explanation=f"{who} is cancelled — connection cannot be completed.",
            uncertainty=uncertainty,
            transfer=transfer,
            weather=weather,
            evaluated_at_utc=now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

    if uncertainty.data_quality == "NO_DATA":
        return RiskAssessment(
            status="UNKNOWN",
            p_miss=0.0,
            buffer_p10_min=None,
            buffer_p50_min=None,
            buffer_p90_min=None,
            leg2_delay_raw_min=leg2_raw,
            leg2_delay_credited_min=leg2_credited,
            leg2_delay_note=leg2_note,
            decision_countdown_min=countdown,
            explanation=f"No live or simulated updates yet for {leg1.train_no}.",
            uncertainty=uncertainty,
            transfer=transfer,
            weather=weather,
            evaluated_at_utc=now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

    sched_gap = minutes_between(parse_utc(leg2.sched_dep_utc), parse_utc(leg1.sched_arr_utc))
    raw_gap = sched_gap + leg2_credited
    margin_mean = raw_gap - uncertainty.mu_delay_min - transfer.mu_xfer_min
    sigma_total = math.sqrt(uncertainty.sigma_arr_min**2 + transfer.sigma_xfer_min**2)
    p_miss = _compute_pmiss(margin_mean, uncertainty.sigma_arr_min, transfer.sigma_xfer_min)

    buf_p50 = round(margin_mean, 1)
    buf_p10 = round(margin_mean - Z_90 * sigma_total, 1)
    buf_p90 = round(margin_mean + Z_90 * sigma_total, 1)
    status = band_from_pmiss(p_miss)

    # Fill platform-shift sensitivity probabilities using the exact same arrival uncertainty
    sens = dict(transfer.sensitivity)
    same_pf_min = float(sens.get("same_pf_min", transfer.mu_xfer_min))
    same_pf_sigma = float(sens.get("same_pf_sigma", transfer.sigma_xfer_min))
    far_fob_min = float(sens.get("cross_fob_min", transfer.mu_xfer_min))
    far_fob_sigma = float(sens.get("cross_fob_sigma", transfer.sigma_xfer_min))

    same_pf_pmiss = _compute_pmiss(
        raw_gap - uncertainty.mu_delay_min - same_pf_min,
        uncertainty.sigma_arr_min,
        same_pf_sigma,
    )
    far_fob_pmiss = _compute_pmiss(
        raw_gap - uncertainty.mu_delay_min - far_fob_min,
        uncertainty.sigma_arr_min,
        far_fob_sigma,
    )
    sens["same_pf_pmiss"] = same_pf_pmiss
    sens["cross_fob_pmiss"] = far_fob_pmiss
    if (
        transfer.relation != "FAR_CROSS_FOB"
        and (far_fob_pmiss - p_miss) >= PLATFORM_SHIFT_WARNING_DELTA
    ):
        same_label = (
            f"Safe on same PF ({same_pf_pmiss * 100:.0f}% miss risk)"
            if same_pf_pmiss < 0.20
            else f"Same PF already carries {same_pf_pmiss * 100:.0f}% miss risk"
        )
        sens["shift_warning"] = (
            f"{same_label}, rising to {far_fob_pmiss * 100:.0f}% if moved across FOB "
            f"({far_fob_min:.0f}m transfer)."
        )
    else:
        sens["shift_warning"] = None

    enriched_transfer = TransferResult(
        pf_arr=transfer.pf_arr,
        pf_dep=transfer.pf_dep,
        relation=transfer.relation,
        island_gap=transfer.island_gap,
        base_min=transfer.base_min,
        mobility_mult=transfer.mobility_mult,
        fob_addon_min=transfer.fob_addon_min,
        elevator_penalty_min=transfer.elevator_penalty_min,
        extra_cushion_min=transfer.extra_cushion_min,
        mu_xfer_min=transfer.mu_xfer_min,
        sigma_xfer_min=transfer.sigma_xfer_min,
        p50_min=transfer.p50_min,
        p90_min=transfer.p90_min,
        explanation=transfer.explanation,
        sensitivity=sens,
    )

    drift_clause = (
        f" (+{uncertainty.drift_proj_min:.1f}m projected drift)"
        if abs(uncertainty.drift_proj_min) >= 0.5
        else ""
    )
    explanation = (
        f"{sched_gap:.0f}m scheduled gap"
        f"{f' + {leg2_credited:.0f}m Leg-2 credit' if leg2_credited > 0 else ''}"
        f" - {uncertainty.mu_delay_min:.1f}m delay{drift_clause}"
        f" - {transfer.mu_xfer_min:.1f}m transfer"
        f" = {buf_p50:+.1f}m buffer (P10 {buf_p10:+.1f}m, sigma {sigma_total:.1f}m)"
        f" -> {p_miss * 100:.0f}% miss risk."
    )

    return RiskAssessment(
        status=status,
        p_miss=p_miss,
        buffer_p10_min=buf_p10,
        buffer_p50_min=buf_p50,
        buffer_p90_min=buf_p90,
        leg2_delay_raw_min=leg2_raw,
        leg2_delay_credited_min=leg2_credited,
        leg2_delay_note=leg2_note,
        decision_countdown_min=countdown,
        explanation=explanation,
        uncertainty=uncertainty,
        transfer=enriched_transfer,
        weather=weather,
        evaluated_at_utc=now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
