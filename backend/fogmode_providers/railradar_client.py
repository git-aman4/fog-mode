"""Thin stdlib HTTP client for the RailRadar Indian Railways API (https://api.railradar.in/v1).

Design notes
- Pure stdlib (urllib) so the Lambda zip stays tiny; the transport is injectable for tests.
- Bearer auth via RAILRADAR_API_KEY (never logged).
- In-process TTL cache: warm Lambdas and multiple journeys sharing a train cost one request.
- Soft request budget (RAILRADAR_MAX_REQUESTS_PER_DAY) protects the free plan (500 req/month).
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.railradar.in"
DEFAULT_TIMEOUT_S = 6.0

# transport(url, headers, timeout) -> (status_code, body_text)
Transport = Callable[[str, dict[str, str], float], tuple[int, str]]


class RailRadarError(RuntimeError):
    """Base error. `code` mirrors RailRadar's error codes where available."""

    def __init__(self, message: str, status: int = 0, code: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class RailRadarAuthError(RailRadarError):
    """401/403 for credential problems (fatal: misconfiguration)."""


class RailRadarNotFound(RailRadarError):
    """404 (unknown train/station) or 422 TRAIN_NOT_RUNNING."""


class RailRadarRateLimited(RailRadarError):
    """429 from upstream or our own soft budget exhausted."""


class RailRadarUnavailable(RailRadarError):
    """5xx, timeout, or network failure (transient)."""


def _urllib_transport(url: str, headers: dict[str, str], timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=headers, method="GET")  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RailRadarUnavailable(f"RailRadar network error: {exc}") from exc


class RailRadarClient:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        transport: Transport | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        max_requests_per_day: int | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.api_key = (api_key or os.environ.get("RAILRADAR_API_KEY", "")).strip()
        self.base_url = (
            base_url or os.environ.get("RAILRADAR_BASE_URL", "") or DEFAULT_BASE_URL
        ).rstrip("/")
        self._transport = transport or _urllib_transport
        self._timeout = timeout_s
        self._clock = clock
        if max_requests_per_day is None:
            raw = os.environ.get("RAILRADAR_MAX_REQUESTS_PER_DAY", "").strip()
            max_requests_per_day = int(raw) if raw.isdigit() else 0  # 0 = unlimited
        self.max_requests_per_day = max_requests_per_day
        self._cache: dict[str, tuple[float, Any]] = {}
        self._day_key = ""
        self._day_count = 0
        self.requests_made = 0

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    # -- budget -----------------------------------------------------------------
    def _consume_budget(self) -> None:
        day = time.strftime("%Y-%m-%d", time.gmtime(self._clock()))
        if day != self._day_key:
            self._day_key, self._day_count = day, 0
        if self.max_requests_per_day and self._day_count >= self.max_requests_per_day:
            raise RailRadarRateLimited(
                f"Local RailRadar budget of {self.max_requests_per_day}/day exhausted.",
                status=429,
                code="LOCAL_BUDGET",
            )
        self._day_count += 1

    # -- core GET ---------------------------------------------------------------
    def get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        ttl_s: float = 0.0,
    ) -> dict[str, Any]:
        """GET /v1{path}; returns the envelope's `data` payload."""
        if not self.configured:
            raise RailRadarAuthError("RAILRADAR_API_KEY is not set.", status=401, code="NO_KEY")
        query = urllib.parse.urlencode(
            {k: ("true" if v is True else "false" if v is False else v)
             for k, v in (params or {}).items() if v is not None}
        )
        url = f"{self.base_url}/v1{path}" + (f"?{query}" if query else "")

        now = self._clock()
        hit = self._cache.get(url)
        if ttl_s > 0 and hit and now - hit[0] < ttl_s:
            return hit[1]

        self._consume_budget()
        self.requests_made += 1
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": "fog-mode/1.0 (+winter-hacks)",
        }
        status, body = self._transport(url, headers, self._timeout)
        payload = self._parse(status, body)
        data = payload.get("data")
        if ttl_s > 0:
            self._cache[url] = (now, data)
            if len(self._cache) > 256:  # crude bound for long-lived containers
                oldest = min(self._cache, key=lambda k: self._cache[k][0])
                self._cache.pop(oldest, None)
        return data

    @staticmethod
    def _parse(status: int, body: str) -> dict[str, Any]:
        try:
            payload = json.loads(body) if body else {}
        except json.JSONDecodeError:
            payload = {}
        err = payload.get("error") if isinstance(payload, dict) else None
        code = str(err.get("code", "")) if isinstance(err, dict) else ""
        msg = (
            str(err.get("message", "")) if isinstance(err, dict) else ""
        ) or f"RailRadar HTTP {status}"
        if status in (401, 403):
            raise RailRadarAuthError(msg, status=status, code=code)
        if status in (404, 422):
            raise RailRadarNotFound(msg, status=status, code=code)
        if status == 429:
            raise RailRadarRateLimited(msg, status=status, code=code)
        if status >= 500 or status == 0:
            raise RailRadarUnavailable(msg, status=status, code=code)
        if status >= 400:
            raise RailRadarError(msg, status=status, code=code)
        if not isinstance(payload, dict) or not payload.get("success", False):
            raise RailRadarError("RailRadar returned an unsuccessful envelope.", status=status)
        return payload

    # -- typed endpoints ----------------------------------------------------------
    def live_status(self, train_no: str, service_date: str | None = None) -> dict[str, Any]:
        ttl = float(os.environ.get("RAILRADAR_LIVE_TTL_S", "90"))
        return self.get(
            f"/trains/{urllib.parse.quote(train_no, safe='')}/live",
            {"date": service_date, "haltsOnly": True},
            ttl_s=ttl,
        )

    def schedule(self, train_no: str) -> dict[str, Any]:
        # Timetables change rarely: cache for 6 h within a warm container.
        return self.get(
            f"/trains/{urllib.parse.quote(train_no, safe='')}",
            {"haltsOnly": True},
            ttl_s=6 * 3600,
        )

    def trains_between(
        self, frm: str, to: str, service_date: str | None = None
    ) -> dict[str, Any]:
        return self.get(
            f"/trains/between/{urllib.parse.quote(frm, safe='')}/{urllib.parse.quote(to, safe='')}",
            {"date": service_date},
            ttl_s=1800,
        )
