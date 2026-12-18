"""Atomic JSON-file JourneyStore for offline local development with restart survival."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fogmode_store.memory_store import MemoryStore


class JsonFileStore(MemoryStore):
    mode = "local-json"

    def __init__(self, path: str | Path = "local_data.json") -> None:
        super().__init__()
        self.path = Path(path)
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        with self._lock:
            self._journeys = dict(raw.get("journeys", {}))
            self._observations = dict(raw.get("observations", {}))
            self._alert_states = {
                (str(item["journey_id"]), int(item.get("connection_index", 0))): item
                for item in raw.get("alert_states", [])
            }
            self._alerts = {
                (str(item["journey_id"]), str(item["sk_ts_id"])): item
                for item in raw.get("alerts", [])
            }
            self._weather = dict(raw.get("weather", {}))

    def _flush(self) -> None:
        with self._lock:
            payload = {
                "journeys": self._journeys,
                "observations": self._observations,
                "alert_states": list(self._alert_states.values()),
                "alerts": list(self._alerts.values()),
                "weather": self._weather,
            }
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, indent=2)
                os.replace(tmp_name, self.path)
            except Exception:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise

    def put_journey(self, journey: dict[str, Any]) -> None:
        super().put_journey(journey)
        self._flush()

    def put_journey_if_tick_matches(
        self, journey: dict[str, Any], expected_tick: int
    ) -> None:
        super().put_journey_if_tick_matches(journey, expected_tick)
        self._flush()

    def delete_journey(self, journey_id: str) -> None:
        super().delete_journey(journey_id)
        self._flush()

    def put_observation(self, obs: dict[str, Any]) -> None:
        super().put_observation(obs)
        self._flush()

    def delete_observations(self, train_key: str) -> int:
        n = super().delete_observations(train_key)
        self._flush()
        return n

    def put_alert_state(self, state: dict[str, Any]) -> None:
        super().put_alert_state(state)
        self._flush()

    def delete_alert_state(self, journey_id: str, connection_index: int = 0) -> None:
        super().delete_alert_state(journey_id, connection_index)
        self._flush()

    def put_alert(self, alert: dict[str, Any]) -> None:
        super().put_alert(alert)
        self._flush()

    def ack_alert(
        self, journey_id: str, sk_ts_id: str, ack_at_utc: str
    ) -> dict[str, Any] | None:
        res = super().ack_alert(journey_id, sk_ts_id, ack_at_utc)
        if res is not None:
            self._flush()
        return res

    def resolve_open_alerts(self, journey_id: str, resolved_at_utc: str) -> int:
        n = super().resolve_open_alerts(journey_id, resolved_at_utc)
        if n > 0:
            self._flush()
        return n

    def delete_alerts_for_journey(self, journey_id: str) -> int:
        n = super().delete_alerts_for_journey(journey_id)
        if n > 0:
            self._flush()
        return n

    def put_weather_cache(self, reading: dict[str, Any]) -> None:
        super().put_weather_cache(reading)
        self._flush()
