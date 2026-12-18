"""Open-Meteo visibility / WMO fog code adapter with 30-min cache & safe fallback."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime

from fogmode_core.constants import (
    FOB_ADDON_CLEAR_MIN,
    FOB_ADDON_DENSE_MIN,
    FOB_ADDON_FOG_MIN,
    FOB_ADDON_MIST_MIN,
    FOG_CLEAR_FACTOR,
    FOG_DENSE_FACTOR,
    FOG_MIST_FACTOR,
    FOG_MODERATE_FACTOR,
    WEATHER_CACHE_TTL_MIN,
    WEATHER_SOURCE_DEFAULT,
    WEATHER_SOURCE_OPEN_METEO,
    WEATHER_SOURCE_SCENARIO,
)
from fogmode_core.models import Station, WeatherReading
from fogmode_core.time_utils import fmt_utc, minutes_between, parse_utc

logger = logging.getLogger(__name__)


def classify_fog(
    visibility_m: float | None,
    weather_code: int | None = None,
) -> tuple[str, float, float]:
    """Return (fog_label, fog_factor, fob_addon_min) from visibility & WMO code."""
    if weather_code == 48 or (visibility_m is not None and visibility_m < 200.0):
        return "DENSE_FOG", FOG_DENSE_FACTOR, FOB_ADDON_DENSE_MIN
    if weather_code == 45 or (visibility_m is not None and visibility_m <= 1000.0):
        return "FOG", FOG_MODERATE_FACTOR, FOB_ADDON_FOG_MIN
    if visibility_m is not None and visibility_m <= 5000.0:
        return "MIST", FOG_MIST_FACTOR, FOB_ADDON_MIST_MIN
    return "CLEAR", FOG_CLEAR_FACTOR, FOB_ADDON_CLEAR_MIN


def weather_from_preset(
    station_code: str, visibility_m: float, now_utc: datetime
) -> WeatherReading:
    label, factor, addon = classify_fog(visibility_m, weather_code=None)
    return WeatherReading(
        station_code=station_code,
        visibility_m=float(visibility_m),
        weather_code=48 if label == "DENSE_FOG" else (45 if label == "FOG" else None),
        fog_factor=factor,
        fog_label=label,
        fob_addon_min=addon,
        source=WEATHER_SOURCE_SCENARIO,
        observed_at_utc=fmt_utc(now_utc),
    )


def _default_http_get(url: str, timeout: float = 3.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "FogMode/1.0 (Winter Hacks AWS)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def get_weather_for_station(
    station: Station,
    now_utc: datetime,
    cache_get: Callable[[str], dict | None] | None = None,
    cache_set: Callable[[dict], None] | None = None,
    scenario_override_vis_m: float | None = None,
    http_get: Callable[[str, float], dict] | None = None,
    allow_network: bool = True,
) -> WeatherReading:
    """Resolve fog reading from scenario preset, cache, Open-Meteo, or clear fallback."""
    if scenario_override_vis_m is not None:
        return weather_from_preset(station.code, scenario_override_vis_m, now_utc)

    if cache_get is not None:
        cached = cache_get(station.code)
        if cached is not None:
            try:
                obs_dt = parse_utc(str(cached["observed_at_utc"]))
                if abs(minutes_between(now_utc, obs_dt)) <= WEATHER_CACHE_TTL_MIN:
                    return WeatherReading(
                        station_code=str(cached["station_code"]),
                        visibility_m=(
                            float(cached["visibility_m"])
                            if cached.get("visibility_m") is not None
                            else None
                        ),
                        weather_code=(
                            int(cached["weather_code"])
                            if cached.get("weather_code") is not None
                            else None
                        ),
                        fog_factor=float(cached["fog_factor"]),
                        fog_label=str(cached["fog_label"]),
                        fob_addon_min=float(cached["fob_addon_min"]),
                        source=str(cached["source"]),
                        observed_at_utc=str(cached["observed_at_utc"]),
                    )
            except (KeyError, TypeError, ValueError):
                pass

    if not allow_network:
        return WeatherReading(
            station_code=station.code,
            visibility_m=None,
            weather_code=None,
            fog_factor=FOG_CLEAR_FACTOR,
            fog_label="CLEAR",
            fob_addon_min=FOB_ADDON_CLEAR_MIN,
            source=WEATHER_SOURCE_DEFAULT,
            observed_at_utc=fmt_utc(now_utc),
        )

    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={station.lat:.4f}&longitude={station.lon:.4f}"
        f"&current=visibility,weather_code&timezone=UTC"
    )
    fetcher = http_get or _default_http_get
    try:
        payload = fetcher(url, 3.0)
        current = payload.get("current") or {}
        vis_raw = current.get("visibility")
        code_raw = current.get("weather_code")
        vis = float(vis_raw) if vis_raw is not None else None
        wcode = int(code_raw) if code_raw is not None else None
        label, factor, addon = classify_fog(vis, wcode)
        reading = WeatherReading(
            station_code=station.code,
            visibility_m=vis,
            weather_code=wcode,
            fog_factor=factor,
            fog_label=label,
            fob_addon_min=addon,
            source=WEATHER_SOURCE_OPEN_METEO,
            observed_at_utc=fmt_utc(now_utc),
        )
        if cache_set is not None:
            cache_set(reading.to_dict())
        return reading
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Open-Meteo lookup failed for %s: %s", station.code, exc)
        return WeatherReading(
            station_code=station.code,
            visibility_m=None,
            weather_code=None,
            fog_factor=FOG_CLEAR_FACTOR,
            fog_label="CLEAR",
            fob_addon_min=FOB_ADDON_CLEAR_MIN,
            source=WEATHER_SOURCE_DEFAULT,
            observed_at_utc=fmt_utc(now_utc),
        )
