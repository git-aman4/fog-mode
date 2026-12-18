"""Single orchestrator chaining uncertainty -> transfer -> alternatives -> risk -> gating."""

from __future__ import annotations

from datetime import datetime

from fogmode_core.alternatives import find_alternatives
from fogmode_core.catalog import Catalog
from fogmode_core.gating import evaluate_gate
from fogmode_core.models import (
    AlertDecision,
    AlertState,
    AlternativeOption,
    LegSnapshot,
    Observation,
    RiskAssessment,
    Station,
    WeatherReading,
)
from fogmode_core.platforms import compute_transfer
from fogmode_core.risk import compute_risk
from fogmode_core.time_utils import parse_utc
from fogmode_core.uncertainty import compute_uncertainty


def evaluate_journey(
    catalog: Catalog,
    state: AlertState,
    leg1: LegSnapshot,
    leg2: LegSnapshot,
    interchange: Station,
    destination_code: str,
    leg1_observations: list[Observation],
    leg2_observations: list[Observation],
    profile: str,
    extra_cushion_min: int,
    weather: WeatherReading,
    now_utc: datetime,
    pf_dep_override: int | None = None,
    alt_platform_overrides: dict[str, int] | None = None,
    tick: int | None = None,
    naive_action: str | None = None,
) -> tuple[RiskAssessment, list[AlternativeOption], AlertState, AlertDecision]:
    """Run one complete, deterministic, side-effect-free assessment & alert-gate cycle."""
    sched_arr = parse_utc(leg1.sched_arr_utc)
    uncertainty = compute_uncertainty(leg1_observations, sched_arr, now_utc, weather)

    pf_arr = (
        uncertainty.last_valid_platform
        if uncertainty.last_valid_platform is not None
        else catalog.leg_arrival_platform(leg1.train_no, interchange.code)
    )
    pf_dep = pf_dep_override if pf_dep_override is not None else leg2.scheduled_platform

    transfer = compute_transfer(
        station=interchange,
        pf_arr=pf_arr,
        pf_dep=pf_dep,
        profile=profile,
        extra_cushion_min=extra_cushion_min,
        weather=weather,
    )

    alternatives = find_alternatives(
        catalog=catalog,
        leg1=leg1,
        current_leg2=leg2,
        interchange=interchange,
        destination_code=destination_code,
        uncertainty=uncertainty,
        pf_arr=pf_arr,
        profile=profile,
        extra_cushion_min=extra_cushion_min,
        weather=weather,
        platform_overrides=alt_platform_overrides,
    )

    assessment = compute_risk(
        leg1=leg1,
        leg2=leg2,
        uncertainty=uncertainty,
        transfer=transfer,
        weather=weather,
        now_utc=now_utc,
        leg2_observations=leg2_observations,
        alternatives=alternatives,
    )

    next_state, decision = evaluate_gate(
        state=state,
        assessment=assessment,
        now_utc=now_utc,
        tick=tick,
        naive_action=naive_action,
    )
    return assessment, alternatives, next_state, decision
