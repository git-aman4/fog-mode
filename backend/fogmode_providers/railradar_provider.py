"""Live observation provider backed by RailRadar `GET /v1/trains/{n}/live`.

Honesty rules (these matter for the uncertainty engine):
- `observed_at_utc` is RailRadar's own `lastUpdatedAt`, NOT the time we polled. If the GPS feed
  goes quiet, observation age grows and sigma widens, which is exactly the "patchy updates"
  behaviour Fog Mode is built around.
- No data (train not started, unknown, rate limited, upstream down) returns None instead of a
  fabricated "on time" sample. The engine then degrades to PATCHY_GAP / DARK / BLIND_SPOT.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

from fogmode_core.constants import PROVIDER_RAILRADAR
from fogmode_core.models import Observation
from fogmode_core.time_utils import fmt_utc, parse_utc

from fogmode_providers.railradar_client import (
    RailRadarAuthError,
    RailRadarClient,
    RailRadarError,
)

logger = logging.getLogger(__name__)

_NOT_TRACKABLE_STATUS = {"not-started", "not_started", "scheduled", "yet-to-start"}
_CANCEL_WORDS = ("cancel",)


def _int_platform(raw: Any) -> int | None:
    if raw is None:
        return None
    m = re.match(r"\s*(\d{1,2})", str(raw))
    return int(m.group(1)) if m else None


def _num(raw: Any) -> float | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    return None


def _is_cancelled(data: dict[str, Any]) -> bool:
    if str(data.get("status", "")).lower() in ("cancelled", "canceled"):
        return True
    for exc in data.get("exceptions") or []:
        if not isinstance(exc, dict):
            continue
        kind = " ".join(str(exc.get(k, "")) for k in ("type", "kind", "status")).lower()
        if any(w in kind for w in _CANCEL_WORDS) and "partial" not in kind:
            return True
    return False


def _find_stop(data: dict[str, Any], station_code: str | None) -> dict[str, Any] | None:
    if not station_code:
        return None
    for stop in data.get("route") or []:
        if isinstance(stop, dict) and str(stop.get("stationCode", "")).upper() == station_code:
            return stop
    return None


def _stop_delay_min(stop: dict[str, Any]) -> float | None:
    """Arrival delay for a stop that already has an actual/estimated arrival."""
    for key in ("delayArrival", "arrivalDelay"):
        val = _num(stop.get(key))
        if val is not None:
            return val
    actual = stop.get("actualArrival") or stop.get("expectedArrival")
    sched = stop.get("scheduledArrival")
    if actual and sched:
        try:
            return (parse_utc(str(actual)) - parse_utc(str(sched))).total_seconds() / 60.0
        except ValueError:
            return None
    return None


def map_live_payload(
    data: dict[str, Any],
    train_key: str,
    now_utc: datetime,
    station_code: str | None = None,
) -> Observation | None:
    """Pure mapping function (unit-tested) from a RailRadar live payload to an Observation."""
    status = str(data.get("status", "")).lower()
    cancelled = _is_cancelled(data)
    if status in _NOT_TRACKABLE_STATUS and not cancelled:
        return None
    if data.get("isLive") is False and not cancelled and status != "completed":
        return None

    stop = _find_stop(data, station_code.upper() if station_code else None)
    delay: float | None = _stop_delay_min(stop) if stop else None
    if delay is None:
        delay = _num(data.get("delayMinutes"))
    if delay is None:
        loc = data.get("currentLocation")
        delay = _num(loc.get("delayMinutes")) if isinstance(loc, dict) else None
    if delay is None and not cancelled:
        return None

    observed = now_utc
    raw_ts = data.get("lastUpdatedAt")
    if raw_ts:
        try:
            ts = parse_utc(str(raw_ts))
            observed = min(ts, now_utc)  # never allow a future-dated observation
        except ValueError:
            pass

    return Observation(
        train_key=train_key,
        observed_at_utc=fmt_utc(observed),
        delay_min=float(delay if delay is not None else 0.0),
        platform=_int_platform(stop.get("platform")) if stop else None,
        cancelled=cancelled,
        provider=PROVIDER_RAILRADAR,
        is_simulated=False,
        fog_visibility_m=None,
        fog_source="default-clear",
    )


class RailRadarProvider:
    name = PROVIDER_RAILRADAR
    is_simulated = False

    def __init__(self, client: RailRadarClient | None = None) -> None:
        self.client = client or RailRadarClient()
        self.last_error: str | None = None

    @property
    def configured(self) -> bool:
        return self.client.configured

    def fetch_observation(
        self,
        train_no: str,
        service_date: str,
        train_key: str,
        now_utc: datetime,
        station_code: str | None = None,
    ) -> Observation | None:
        try:
            data = self.client.live_status(train_no, service_date)
        except RailRadarAuthError:
            self.last_error = "AUTH"
            raise
        except RailRadarError as exc:
            self.last_error = exc.code or f"HTTP_{exc.status}"
            logger.warning("RailRadar live fetch failed for %s: %s", train_no, exc)
            return None
        self.last_error = None
        if not isinstance(data, dict):
            return None
        return map_live_payload(data, train_key, now_utc, station_code)
