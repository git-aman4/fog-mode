"""Tests for MemoryStore, JsonFileStore persistence, conditional tick lock, and Decimal codec."""

from __future__ import annotations

import math
from decimal import Decimal

import pytest
from fogmode_store.dynamo_store import from_ddb, to_ddb
from fogmode_store.json_store import JsonFileStore
from fogmode_store.memory_store import MemoryStore
from fogmode_store.protocol import ConditionalUpdateError


def test_ddb_decimal_round_trip_and_non_finite_rejected():
    payload = {
        "journey_id": "abc",
        "p_miss": 0.612345,
        "count": 3,
        "flag": True,
        "nested": [{"buf": -4.25, "zero": 0.0, "empty": None}],
    }
    encoded = to_ddb(payload)
    assert isinstance(encoded["p_miss"], Decimal)
    assert isinstance(encoded["count"], int)
    assert encoded["flag"] is True
    decoded = from_ddb(encoded)
    assert decoded["p_miss"] == pytest.approx(0.612345, abs=1e-6)
    assert decoded["nested"][0]["zero"] == 0
    assert decoded["nested"][0]["empty"] is None

    with pytest.raises(ValueError, match="Non-finite float"):
        to_ddb({"bad": math.nan})
    with pytest.raises(ValueError, match="Non-finite float"):
        to_ddb({"bad": math.inf})


def test_memory_and_json_store_full_lifecycle(tmp_path):
    store = JsonFileStore(tmp_path / "state.json")
    store.put_journey(
        {
            "journey_id": "j1",
            "replay_tick": 1,
            "created_at_utc": "2026-12-19T22:00:00Z",
            "next_eval_at_utc": "2026-12-19T22:01:00Z",
        }
    )
    with pytest.raises(ConditionalUpdateError):
        store.put_journey_if_tick_matches(
            {"journey_id": "j1", "replay_tick": 2, "next_eval_at_utc": "2026-12-19T22:02:00Z"},
            expected_tick=99,
        )
    store.put_journey_if_tick_matches(
        {
            "journey_id": "j1",
            "replay_tick": 2,
            "created_at_utc": "2026-12-19T22:00:00Z",
            "next_eval_at_utc": "2026-12-19T22:02:00Z",
        },
        expected_tick=1,
    )
    store.put_alert(
        {
            "journey_id": "j1",
            "sk_ts_id": "20261219T220200Z_a1",
            "acknowledged_at_utc": None,
            "resolved_at_utc": None,
        }
    )
    # Reload from disk to prove atomic JSON persistence
    reloaded = JsonFileStore(tmp_path / "state.json")
    assert reloaded.get_journey("j1")["replay_tick"] == 2
    assert reloaded.ack_alert("j1", "20261219T220200Z_a1", "2026-12-19T22:05:00Z") is not None
    assert reloaded.resolve_open_alerts("j1", "2026-12-19T22:10:00Z") == 1
    assert len(reloaded.list_due_journeys("2026-12-19T22:03:00Z")) == 1
    assert len(reloaded.list_due_journeys("2026-12-19T22:01:00Z")) == 0

    mem = MemoryStore()
    mem.put_weather_cache({"station_code": "CNB", "fog_label": "DENSE_FOG"})
    assert mem.get_weather_cache("cnb")["fog_label"] == "DENSE_FOG"
