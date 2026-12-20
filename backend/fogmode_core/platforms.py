"""Station platform-change transfer model with mobility and winter FOB crowd context."""

from __future__ import annotations

from fogmode_core.constants import (
    ELEVATOR_ABSENT_PENALTY_MIN,
    MOBILITY_LABELS,
    MOBILITY_MULTIPLIERS,
    XFER_BASE_FOB_MIN,
    XFER_FAR_CROSS_FOB_MIN,
    XFER_FAR_CROSS_FOB_SIGMA,
    XFER_FOB_SIGMA,
    XFER_PER_ISLAND_GAP_MIN,
    XFER_SAME_ISLAND_MIN,
    XFER_SAME_ISLAND_SIGMA,
    XFER_SAME_PLATFORM_MIN,
    XFER_SAME_PLATFORM_SIGMA,
    XFER_UNKNOWN_MEAN_MIN,
    XFER_UNKNOWN_SIGMA,
)
from fogmode_core.models import Station, TransferResult, WeatherReading

Z_90 = 1.2816


def _calc_components(
    base_min: float,
    base_sigma: float,
    relation: str,
    profile: str,
    station: Station,
    weather: WeatherReading,
    extra_cushion_min: int,
) -> tuple[float, float, float, float]:
    mult = MOBILITY_MULTIPLIERS[profile]
    same_deck = relation in ("SAME_PLATFORM", "SAME_ISLAND")
    fob_addon = weather.fob_addon_min * (0.5 if same_deck else 1.0)
    elevator_penalty = (
        ELEVATOR_ABSENT_PENALTY_MIN
        if (profile == "elderly_wheelchair" and not station.has_elevator and not same_deck)
        else 0.0
    )
    mu_xfer = round(base_min * mult + fob_addon + elevator_penalty + extra_cushion_min, 2)
    sigma_xfer = round(base_sigma * mult, 2)
    return mu_xfer, sigma_xfer, round(fob_addon, 2), round(elevator_penalty, 2)


def _classify_relation(
    station: Station,
    pf_arr: int | None,
    pf_dep: int | None,
) -> tuple[float, float, str, int | None]:
    if pf_arr is not None and pf_arr == pf_dep:
        return XFER_SAME_PLATFORM_MIN, XFER_SAME_PLATFORM_SIGMA, "SAME_PLATFORM", 0
    i_arr = station.island_of(pf_arr)
    i_dep = station.island_of(pf_dep)
    if pf_arr is None or pf_dep is None or i_arr is None or i_dep is None:
        return XFER_UNKNOWN_MEAN_MIN, XFER_UNKNOWN_SIGMA, "UNKNOWN", None
    if pf_arr == pf_dep:
        return XFER_SAME_PLATFORM_MIN, XFER_SAME_PLATFORM_SIGMA, "SAME_PLATFORM", 0
    if i_arr == i_dep:
        return XFER_SAME_ISLAND_MIN, XFER_SAME_ISLAND_SIGMA, "SAME_ISLAND", 0
    gap = abs(i_arr - i_dep)
    if gap >= 3 or abs(pf_arr - pf_dep) >= 6:
        return XFER_FAR_CROSS_FOB_MIN, XFER_FAR_CROSS_FOB_SIGMA, "FAR_CROSS_FOB", gap
    base = XFER_BASE_FOB_MIN + XFER_PER_ISLAND_GAP_MIN * (gap - 1)
    return base, XFER_FOB_SIGMA, "CROSS_FOB", gap


def compute_transfer(
    station: Station,
    pf_arr: int | None,
    pf_dep: int | None,
    profile: str,
    extra_cushion_min: int,
    weather: WeatherReading,
) -> TransferResult:
    """Compute transfer time distribution [p50, p90] and platform-shift sensitivity baselines."""
    if profile not in MOBILITY_MULTIPLIERS:
        allowed = ", ".join(MOBILITY_MULTIPLIERS)
        raise ValueError(f"Unknown passenger_profile '{profile}'; expected one of: {allowed}")

    mult = MOBILITY_MULTIPLIERS[profile]
    base_min, base_sigma, relation, gap = _classify_relation(station, pf_arr, pf_dep)
    mu_xfer, sigma_xfer, fob_addon, elevator_penalty = _calc_components(
        base_min=base_min,
        base_sigma=base_sigma,
        relation=relation,
        profile=profile,
        station=station,
        weather=weather,
        extra_cushion_min=extra_cushion_min,
    )
    p50_min = mu_xfer
    p90_min = round(mu_xfer + Z_90 * sigma_xfer, 2)

    same_pf_mu, same_pf_sigma, _, _ = _calc_components(
        XFER_SAME_PLATFORM_MIN,
        XFER_SAME_PLATFORM_SIGMA,
        "SAME_PLATFORM",
        profile,
        station,
        weather,
        extra_cushion_min,
    )
    far_fob_mu, far_fob_sigma, _, _ = _calc_components(
        XFER_FAR_CROSS_FOB_MIN,
        XFER_FAR_CROSS_FOB_SIGMA,
        "FAR_CROSS_FOB",
        profile,
        station,
        weather,
        extra_cushion_min,
    )

    label = MOBILITY_LABELS[profile]
    if relation == "UNKNOWN":
        desc = f"Unknown platform at {station.code} (PF {pf_arr or '?'} -> PF {pf_dep or '?'})"
    elif relation == "SAME_PLATFORM":
        desc = f"Same platform PF {pf_arr} at {station.code}"
    elif relation == "SAME_ISLAND":
        desc = f"Same island PF {pf_arr} -> PF {pf_dep} at {station.code}"
    elif relation == "CROSS_FOB":
        desc = f"Cross-FOB PF {pf_arr} -> PF {pf_dep} ({gap} island hop{'s' if gap != 1 else ''})"
    else:
        desc = f"Far cross-FOB PF {pf_arr} -> PF {pf_dep} at {station.code}"

    parts = [desc, f"{label} (x{mult:.2f})"]
    if fob_addon > 0:
        parts.append(f"+{fob_addon:.1f}m fog/crowd")
    if elevator_penalty > 0:
        parts.append(f"+{elevator_penalty:.0f}m no-elevator")
    if extra_cushion_min > 0:
        parts.append(f"+{extra_cushion_min}m cushion")
    explanation = " · ".join(parts) + f" = {p50_min:.1f}m typical ({p90_min:.1f}m P90)."

    return TransferResult(
        pf_arr=pf_arr,
        pf_dep=pf_dep,
        relation=relation,
        island_gap=gap,
        base_min=base_min,
        mobility_mult=mult,
        fob_addon_min=fob_addon,
        elevator_penalty_min=elevator_penalty,
        extra_cushion_min=extra_cushion_min,
        mu_xfer_min=mu_xfer,
        sigma_xfer_min=sigma_xfer,
        p50_min=p50_min,
        p90_min=p90_min,
        explanation=explanation,
        sensitivity={
            "same_pf_min": same_pf_mu,
            "same_pf_sigma": same_pf_sigma,
            "same_pf_pmiss": None,
            "cross_fob_min": far_fob_mu,
            "cross_fob_sigma": far_fob_sigma,
            "cross_fob_pmiss": None,
            "shift_warning": None,
        },
    )
