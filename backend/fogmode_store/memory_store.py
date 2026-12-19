"""In-memory JourneyStore for fast unit/integration tests and ephemeral local runs."""

from __future__ import annotations

import copy
import threading
from typing import Any

from fogmode_store.protocol import ConditionalUpdateError

WEATHER_PREFIX = "__WEATHER__#"
RESERVED_PREFIX = "__"


class MemoryStore:
    mode = "memory"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._journeys: dict[str, dict[str, Any]] = {}
        self._observations: dict[str, dict[str, dict[str, Any]]] = {}
        self._alert_states: dict[tuple[str, int], dict[str, Any]] = {}
        self._alerts: dict[tuple[str, str], dict[str, Any]] = {}
        self._weather: dict[str, dict[str, Any]] = {}

    def put_journey(self, journey: dict[str, Any]) -> None:
        with self._lock:
            self._journeys[str(journey["journey_id"])] = copy.deepcopy(journey)

    def put_journey_if_tick_matches(
        self, journey: dict[str, Any], expected_tick: int
    ) -> None:
        with self._lock:
            jid = str(journey["journey_id"])
            current = self._journeys.get(jid)
            if current is None or int(current.get("replay_tick", 0)) != expected_tick:
                raise ConditionalUpdateError(
                    f"Journey {jid} replay_tick mismatch (expected {expected_tick})"
                )
            self._journeys[jid] = copy.deepcopy(journey)

    def get_journey(self, journey_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._journeys.get(journey_id)
            return copy.deepcopy(row) if row is not None else None

    def list_journeys(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(v)
                for k, v in self._journeys.items()
                if not k.startswith(RESERVED_PREFIX)
            ]
        rows.sort(key=lambda r: str(r.get("created_at_utc", "")), reverse=True)
        return rows[:limit]

    def delete_journey(self, journey_id: str) -> None:
        with self._lock:
            self._journeys.pop(journey_id, None)
            self._alert_states.pop((journey_id, 0), None)
            for key in [k for k in self._alerts if k[0] == journey_id]:
                self._alerts.pop(key, None)

    def list_due_journeys(self, now_utc_iso: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            due = [
                copy.deepcopy(v)
                for k, v in self._journeys.items()
                if not k.startswith(RESERVED_PREFIX)
                and str(v.get("next_eval_at_utc") or "") <= now_utc_iso
            ]
        due.sort(key=lambda r: str(r.get("next_eval_at_utc", "")))
        return due[:limit]

    def put_observation(self, obs: dict[str, Any]) -> None:
        with self._lock:
            tk = str(obs["train_key"])
            ts = str(obs["observed_at_utc"])
            bucket = self._observations.setdefault(tk, {})
            bucket[ts] = copy.deepcopy(obs)

    def list_observations(self, train_key: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            bucket = self._observations.get(train_key, {})
            rows = [copy.deepcopy(v) for v in bucket.values()]
        rows.sort(key=lambda r: str(r.get("observed_at_utc", "")))
        return rows[-limit:]

    def delete_observations(self, train_key: str) -> int:
        with self._lock:
            removed = self._observations.pop(train_key, {})
            return len(removed)

    def get_alert_state(
        self, journey_id: str, connection_index: int = 0
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._alert_states.get((journey_id, connection_index))
            return copy.deepcopy(row) if row is not None else None

    def put_alert_state(self, state: dict[str, Any]) -> None:
        with self._lock:
            key = (str(state["journey_id"]), int(state.get("connection_index", 0)))
            self._alert_states[key] = copy.deepcopy(state)

    def delete_alert_state(self, journey_id: str, connection_index: int = 0) -> None:
        with self._lock:
            self._alert_states.pop((journey_id, connection_index), None)

    def put_alert(self, alert: dict[str, Any]) -> None:
        with self._lock:
            key = (str(alert["journey_id"]), str(alert["sk_ts_id"]))
            self._alerts[key] = copy.deepcopy(alert)

    def list_alerts(
        self, journey_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(v)
                for (jid, _), v in self._alerts.items()
                if journey_id is None or jid == journey_id
            ]
        rows.sort(key=lambda r: str(r.get("sk_ts_id", "")), reverse=True)
        return rows[:limit]

    def ack_alert(
        self, journey_id: str, sk_ts_id: str, ack_at_utc: str
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._alerts.get((journey_id, sk_ts_id))
            if row is None:
                return None
            row["acknowledged_at_utc"] = ack_at_utc
            return copy.deepcopy(row)

    def resolve_open_alerts(self, journey_id: str, resolved_at_utc: str) -> int:
        count = 0
        with self._lock:
            for (jid, _), row in self._alerts.items():
                if jid == journey_id and row.get("resolved_at_utc") is None:
                    row["resolved_at_utc"] = resolved_at_utc
                    count += 1
        return count

    def delete_alerts_for_journey(self, journey_id: str) -> int:
        with self._lock:
            keys = [k for k in self._alerts if k[0] == journey_id]
            for key in keys:
                self._alerts.pop(key, None)
            return len(keys)

    def get_weather_cache(self, station_code: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._weather.get(station_code.upper())
            return copy.deepcopy(row) if row is not None else None

    def put_weather_cache(self, reading: dict[str, Any]) -> None:
        with self._lock:
            self._weather[str(reading["station_code"]).upper()] = copy.deepcopy(reading)
