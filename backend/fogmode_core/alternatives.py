"""Fog-aware onward alternative search and BEST_OPTION / SAFEST / FASTEST ranking."""

from __future__ import annotations

import math

from fogmode_core.catalog import Catalog
from fogmode_core.constants import (
    ALT_BEST_MIN_PCATCH,
    ALT_FASTEST_MIN_PCATCH,
    ALT_MIN_LIST_PCATCH,
)
from fogmode_core.models import (
    AlternativeOption,
    LegSnapshot,
    Station,
    UncertaintyResult,
    WeatherReading,
)
from fogmode_core.platforms import compute_transfer
from fogmode_core.risk import Z_90, norm_cdf
from fogmode_core.time_utils import minutes_between, parse_utc


def find_alternatives(
    catalog: Catalog,
    leg1: LegSnapshot,
    current_leg2: LegSnapshot,
    interchange: Station,
    destination_code: str,
    uncertainty: UncertaintyResult,
    pf_arr: int | None,
    profile: str,
    extra_cushion_min: int,
    weather: WeatherReading,
    cancelled_trains: set[str] | None = None,
    platform_overrides: dict[str, int] | None = None,
) -> list[AlternativeOption]:
    """Find and rank feasible onward alternatives using the exact same uncertainty & PF model."""
    cancelled = cancelled_trains or set()
    pf_overrides = platform_overrides or {}
    ref_arr_utc = parse_utc(uncertainty.mu_arr_utc)
    orig_arr_utc = parse_utc(current_leg2.sched_arr_utc)
    candidates = catalog.find_onward_candidates(
        from_station=interchange.code,
        to_station=destination_code,
        ref_arr_utc=ref_arr_utc,
        exclude_train_no=current_leg2.train_no,
    )

    leg1_sched_arr = parse_utc(leg1.sched_arr_utc)
    options: list[AlternativeOption] = []
    for cand in candidates:
        if cand.train_no in cancelled:
            continue
        cand_pf = pf_overrides.get(cand.train_no, cand.scheduled_platform)
        dep_utc = parse_utc(cand.sched_dep_utc)
        arr_utc = parse_utc(cand.sched_arr_utc)
        xfer = compute_transfer(
            station=interchange,
            pf_arr=pf_arr,
            pf_dep=cand_pf,
            profile=profile,
            extra_cushion_min=extra_cushion_min,
            weather=weather,
        )
        raw_gap = minutes_between(dep_utc, leg1_sched_arr)
        margin_mean = raw_gap - uncertainty.mu_delay_min - xfer.mu_xfer_min
        if uncertainty.data_quality == "NO_DATA":
            margin_mean = minutes_between(dep_utc, leg1_sched_arr) - xfer.mu_xfer_min
            sigma_tot = max(0.5, xfer.sigma_xfer_min)
        else:
            sigma_tot = max(0.5, math.sqrt(uncertainty.sigma_arr_min**2 + xfer.sigma_xfer_min**2))
        p_catch = round(max(0.0, min(1.0, norm_cdf(margin_mean / sigma_tot))), 4)
        if p_catch < ALT_MIN_LIST_PCATCH:
            continue
        buf_p50 = round(margin_mean, 1)
        buf_p10 = round(margin_mean - Z_90 * sigma_tot, 1)
        extra_travel = round(minutes_between(arr_utc, orig_arr_utc), 0)
        tight = p_catch < ALT_BEST_MIN_PCATCH
        options.append(
            AlternativeOption(
                option_id=f"{cand.train_no}:{cand.service_date}",
                train_no=cand.train_no,
                train_name=cand.train_name,
                from_station=cand.from_station,
                to_station=cand.to_station,
                service_date=cand.service_date,
                dep_utc=cand.sched_dep_utc,
                arr_utc=cand.sched_arr_utc,
                platform=cand_pf,
                p_catch=p_catch,
                buffer_p50_min=buf_p50,
                buffer_p10_min=buf_p10,
                delay_min=0.0,
                extra_travel_min=extra_travel,
                tag=None,
                tight=tight,
                reason=(
                    f"PF {cand_pf or '?'} ({xfer.p50_min:.1f}m transfer) · "
                    f"{buf_p50:+.0f}m buffer · {p_catch * 100:.0f}% catch odds"
                ),
            )
        )

    if not options:
        return []

    best_id: str | None = None
    safest_id: str | None = None
    fastest_id: str | None = None

    comfortable = [o for o in options if o.p_catch >= ALT_BEST_MIN_PCATCH]
    if comfortable:
        best_opt = min(comfortable, key=lambda o: parse_utc(o.arr_utc))
        best_id = best_opt.option_id

    safest_opt = max(options, key=lambda o: (o.p_catch, o.buffer_p10_min))
    safest_id = safest_opt.option_id

    fast_pool = [o for o in options if o.p_catch >= ALT_FASTEST_MIN_PCATCH]
    if fast_pool:
        fastest_opt = min(fast_pool, key=lambda o: parse_utc(o.arr_utc))
        fastest_id = fastest_opt.option_id

    tagged: list[AlternativeOption] = []
    for opt in options:
        tag: str | None = None
        if opt.option_id == best_id:
            tag = "BEST_OPTION"
        elif opt.option_id == fastest_id:
            tag = "FASTEST"
        elif opt.option_id == safest_id:
            tag = "SAFEST"
        tagged.append(
            AlternativeOption(
                option_id=opt.option_id,
                train_no=opt.train_no,
                train_name=opt.train_name,
                from_station=opt.from_station,
                to_station=opt.to_station,
                service_date=opt.service_date,
                dep_utc=opt.dep_utc,
                arr_utc=opt.arr_utc,
                platform=opt.platform,
                p_catch=opt.p_catch,
                buffer_p50_min=opt.buffer_p50_min,
                buffer_p10_min=opt.buffer_p10_min,
                delay_min=opt.delay_min,
                extra_travel_min=opt.extra_travel_min,
                tag=tag,
                tight=opt.tight,
                reason=opt.reason,
            )
        )

    priority = {"BEST_OPTION": 0, "FASTEST": 1, "SAFEST": 2, None: 3}
    tagged.sort(key=lambda o: (priority[o.tag], parse_utc(o.arr_utc)))
    return tagged
