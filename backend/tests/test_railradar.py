"""RailRadar integration tests using canned payloads shaped like the official API docs.

No network: the HTTP transport is injected. Payload shapes follow
https://railradar.in/docs (live status, schedule, trains-between).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from fogmode_core.catalog import Catalog
from fogmode_core.time_utils import parse_utc
from fogmode_handlers.api import dispatch
from fogmode_handlers.service import FogModeService, ServiceError
from fogmode_providers.railradar_client import (
    RailRadarAuthError,
    RailRadarClient,
    RailRadarNotFound,
    RailRadarRateLimited,
    RailRadarUnavailable,
)
from fogmode_providers.railradar_provider import RailRadarProvider, map_live_payload
from fogmode_store.memory_store import MemoryStore

NOW = datetime(2026, 12, 20, 22, 0, tzinfo=UTC)  # 03:30 IST on 21 Dec


def _env(data: Any) -> str:
    return json.dumps({"success": True, "data": data, "meta": {"traceId": "t"}})


def _err(code: str, msg: str = "boom") -> str:
    return json.dumps({"success": False, "error": {"code": code, "message": msg}})


SCHEDULE_A = {  # leg 1: NDLS -> CNB (overnight, day 1 -> day 2)
    "train": {"number": "12001", "name": "Test Fog Express", "runDays": list(
        ["mon", "tue", "wed", "thu", "fri", "sat", "sun"])},
    "route": [
        {
            "sequence": 1,
            "station": {"code": "NDLS", "name": "New Delhi", "lat": 28.64, "lng": 77.21},
            "platform": "4",
            "departure": "22:00",
            "departureDay": 1,
        },
        {
            "sequence": 2,
            "station": {"code": "CNB", "name": "Kanpur Central", "lat": 26.45, "lng": 80.35},
            "platform": "2",
            "arrival": "03:30",
            "arrivalDay": 2,
            "departure": "03:35",
            "departureDay": 2,
        },
    ],
}
SCHEDULE_B = {  # leg 2: CNB -> XYZ (real-looking unknown station)
    "train": {"number": "13002", "name": "Onward Passenger", "runDays": ["sat", "sun", "mon"]},
    "route": [
        {
            "sequence": 1,
            "station": {"code": "CNB", "name": "Kanpur Central", "lat": 26.45, "lng": 80.35},
            "platform": "6",
            "departure": "04:10",
            "departureDay": 1,
        },
        {"sequence": 2, "station": {"code": "XYZ", "name": "Xyz Jn", "lat": 25.0, "lng": 81.0},
         "platform": "1", "arrival": "07:00", "arrivalDay": 1},
    ],
}
BETWEEN = {
    "from": {"code": "CNB", "name": "Kanpur Central"},
    "to": {"code": "XYZ", "name": "Xyz Jn"},
    "count": 1,
    "trains": [
        {
            "train": {"number": "14003", "name": "Alt Express", "runDays": ["sun"]},
            "from": {"code": "CNB", "departure": "05:00", "day": 1, "sequence": 3},
            "to": {"code": "XYZ", "arrival": "08:10", "day": 1, "sequence": 9},
            "duration": 190,
        }
    ],
}


def _live_payload(delay: int = 22, **over: Any) -> dict[str, Any]:
    base = {
        "trainNumber": "12001",
        "status": "running",
        "isLive": True,
        "lastUpdatedAt": "2026-12-21T03:20:00+05:30",  # 21:50Z -> 10 min before NOW
        "delayMinutes": delay,
        "route": [
            {"stationCode": "NDLS", "status": "departed", "platform": "4"},
            {"stationCode": "CNB", "status": "upcoming", "platform": "2",
             "scheduledArrival": "2026-12-21T03:30:00+05:30"},
        ],
        "exceptions": [],
    }
    base.update(over)
    return base


class FakeTransport:
    def __init__(self, routes: dict[str, tuple[int, str]]) -> None:
        self.routes, self.calls = routes, []

    def __call__(self, url: str, headers: dict[str, str], timeout: float) -> tuple[int, str]:
        self.calls.append((url, headers))
        for frag, resp in self.routes.items():
            if frag in url:
                return resp
        return 404, _err("NOT_FOUND")


def _client(routes: dict[str, tuple[int, str]], **kw: Any) -> tuple[RailRadarClient, FakeTransport]:
    t = FakeTransport(routes)
    return RailRadarClient(api_key="rr_live_test", transport=t, **kw), t


# ---------------------------------------------------------------- client -------------------------
def test_client_sends_bearer_and_caches():
    c, t = _client({"/trains/12001/live": (200, _env(_live_payload()))})
    c.live_status("12001", "2026-12-20")
    c.live_status("12001", "2026-12-20")
    assert len(t.calls) == 1  # second call served from the TTL cache
    url, headers = t.calls[0]
    assert headers["Authorization"] == "Bearer rr_live_test"
    assert "haltsOnly=true" in url and "date=2026-12-20" in url


def test_client_error_mapping():
    for status, code, exc in [
        (401, "UNAUTHORIZED", RailRadarAuthError),
        (404, "TRAIN_NOT_FOUND", RailRadarNotFound),
        (422, "TRAIN_NOT_RUNNING", RailRadarNotFound),
        (429, "RATE_LIMITED", RailRadarRateLimited),
        (503, "UPSTREAM", RailRadarUnavailable),
    ]:
        c, _ = _client({"/live": (status, _err(code))})
        with pytest.raises(exc):
            c.live_status("12001")


def test_client_requires_key_and_budget():
    c = RailRadarClient(api_key="", transport=FakeTransport({}))
    with pytest.raises(RailRadarAuthError):
        c.live_status("12001")
    c2, _ = _client({"/live": (200, _env(_live_payload()))}, max_requests_per_day=1)
    c2.get("/trains/1/live")
    with pytest.raises(RailRadarRateLimited):
        c2.get("/trains/2/live")


# -------------------------------------------------------------- provider mapping -----------------
def test_map_live_uses_feed_timestamp_not_poll_time():
    obs = map_live_payload(_live_payload(22), "12001#2026-12-20", NOW, "CNB")
    assert obs is not None
    assert obs.delay_min == 22.0 and obs.platform == 2 and not obs.cancelled
    assert obs.observed_at_utc == "2026-12-20T21:50:00Z"  # stale feed => age grows => sigma widens
    assert obs.is_simulated is False and obs.provider == "railradar-live"


def test_map_live_prefers_stop_level_arrival_delay():
    p = _live_payload(5)
    p["route"][1]["delayArrival"] = 31
    obs = map_live_payload(p, "k", NOW, "CNB")
    assert obs is not None and obs.delay_min == 31.0


def test_map_live_future_timestamp_is_clamped():
    obs = map_live_payload(_live_payload(lastUpdatedAt="2026-12-22T00:00:00+05:30"), "k", NOW)
    assert obs is not None and parse_utc(obs.observed_at_utc) <= NOW


def test_map_live_not_started_returns_none_and_cancel_detected():
    assert map_live_payload(_live_payload(status="not-started"), "k", NOW) is None
    assert map_live_payload(_live_payload(isLive=False, status="running"), "k", NOW) is None
    cancelled = map_live_payload(
        _live_payload(exceptions=[{"type": "cancellation"}]), "k", NOW, "CNB"
    )
    assert cancelled is not None and cancelled.cancelled
    partial = map_live_payload(
        _live_payload(exceptions=[{"type": "partial-cancellation"}]), "k", NOW, "CNB"
    )
    assert partial is not None and not partial.cancelled


def test_provider_degrades_to_none_on_upstream_failure_but_raises_on_auth():
    c, _ = _client({"/live": (503, _err("UPSTREAM"))})
    prov = RailRadarProvider(c)
    assert prov.fetch_observation("12001", "2026-12-20", "k", NOW) is None
    assert prov.last_error
    c2, _ = _client({"/live": (401, _err("UNAUTHORIZED"))})
    with pytest.raises(RailRadarAuthError):
        RailRadarProvider(c2).fetch_observation("12001", "2026-12-20", "k", NOW)


# --------------------------------------------------------------- full live journey --------------
def _service(
    extra: dict[str, tuple[int, str]] | None = None,
) -> tuple[FogModeService, FakeTransport]:
    routes = {
        "/trains/12001/live": (200, _env(_live_payload(40))),
        "/trains/between/CNB/XYZ": (200, _env(BETWEEN)),
        "/trains/12001": (200, _env(SCHEDULE_A)),
        "/trains/13002": (200, _env(SCHEDULE_B)),
    }
    routes.update(extra or {})
    client, transport = _client(routes)
    svc = FogModeService(
        store=MemoryStore(),
        catalog=Catalog(),
        allow_weather_network=False,
        live_provider=RailRadarProvider(client),
    )
    return svc, transport


PAYLOAD = {
    "origin": "NDLS",
    "interchange_station": "CNB",
    "destination": "XYZ",
    "leg1_train_no": "12001",
    "leg2_train_no": "13002",
    "service_date": "2026-12-20",
    "passenger_profile": "solo_light",
    "extra_cushion_min": 0,
}


def test_live_journey_builds_real_legs_and_marks_data_mode():
    svc, _ = _service()
    res = svc.create_journey(PAYLOAD)
    j = res["journey"]
    assert j["data_mode"] == "live"
    # NDLS 22:00 IST on 20 Dec -> 16:30Z; CNB arrival 03:30 IST on 21 Dec -> 22:00Z
    assert j["legs"][0]["sched_arr_utc"] == "2026-12-20T22:00:00Z"
    assert j["legs"][1]["sched_dep_utc"] == "2026-12-20T22:40:00Z"  # 04:10 IST 21 Dec
    assert j["legs"][1]["service_date"] == "2026-12-21"  # Leg 2 source date differs; resolved
    assert j["live_catalog"]["trains"] and j["live_catalog"]["stations"]


def test_live_journey_uses_unknown_topology_honestly():
    svc, _ = _service()
    j = svc.create_journey(PAYLOAD)["journey"]
    detail = svc.get_assessment_detail(j["journey_id"])
    xfer = detail["assessment"]["transfer"]
    assert "CNB" in {j["interchange_station"]}
    # CNB is curated (has topology) so platform 2 -> 6 is classified by the curated islands.
    assert xfer["relation"] in {"CROSS_FOB", "FAR_CROSS_FOB", "SAME_ISLAND", "SAME_PLATFORM"}


def test_unknown_station_hub_falls_back_to_unknown_relation():
    c = Catalog()
    from fogmode_providers.railradar_timetable import parse_schedule

    train, stations = parse_schedule(SCHEDULE_B)
    xyz = next(s for s in stations if s.code == "XYZ")
    assert xyz.islands == () and xyz.has_elevator is False
    from fogmode_core.platforms import _classify_relation

    assert _classify_relation(xyz, 1, 2)[2] == "UNKNOWN"
    assert _classify_relation(xyz, 3, 3)[2] == "SAME_PLATFORM"
    assert c.get_station("CNB").islands  # curated topology preserved


def test_refresh_stores_live_observation_and_keeps_shared_train_key():
    svc, t = _service()
    j = svc.create_journey(PAYLOAD)["journey"]
    # Force the poll window open regardless of the real wall clock.
    svc._in_poll_window = lambda leg, wall: True  # type: ignore[method-assign]
    res = svc.refresh_journey(j["journey_id"])
    assert res["journey"]["data_quality"] != "NO_DATA"
    key = "12001#2026-12-20"
    obs = svc.store.list_observations(key)
    assert obs and obs[0]["provider"] == "railradar-live" and obs[0]["delay_min"] == 40.0


def test_outside_poll_window_makes_no_api_call():
    svc, t = _service()
    j = svc.create_journey(PAYLOAD)["journey"]  # real clock is far from Dec 2026 night window
    before = len([c for c in t.calls if "/live" in c[0]])
    svc.refresh_journey(j["journey_id"])
    assert len([c for c in t.calls if "/live" in c[0]]) == before


def test_alternative_stubs_respect_run_days_and_hydrate_after_cold_start():
    svc, _ = _service()
    j = svc.create_journey(PAYLOAD)["journey"]
    # Simulate a cold-started Lambda: brand-new service/catalog, only the store survives.
    cold = FogModeService(
        store=svc.store,
        catalog=Catalog(),
        allow_weather_network=False,
        live_provider=None,
    )
    detail = cold.get_assessment_detail(j["journey_id"])  # must not raise unknown station/train
    assert detail["assessment"]["status"]
    assert "14003" in cold.catalog.trains
    assert cold.catalog.trains["14003"].run_days == ("sun",)


def test_unknown_trains_without_key_give_clear_error():
    svc = FogModeService(store=MemoryStore(), catalog=Catalog(), allow_weather_network=False)
    assert svc.live_provider is None
    with pytest.raises(ServiceError) as ei:
        svc.create_journey(PAYLOAD)
    assert ei.value.code == "LIVE_DATA_DISABLED"


def test_live_upstream_errors_map_to_service_errors():
    svc, _ = _service({"/trains/12001": (503, _err("UPSTREAM"))})
    with pytest.raises(ServiceError) as ei:
        svc.create_journey(PAYLOAD)
    assert ei.value.code == "LIVE_DATA_UNAVAILABLE" and ei.value.status_code == 503
    svc2, _ = _service({"/trains/12001": (404, _err("TRAIN_NOT_FOUND"))})
    with pytest.raises(ServiceError) as ei2:
        svc2.create_journey(PAYLOAD)
    assert ei2.value.code == "VALIDATION_ERROR"


def test_api_live_search_and_meta():
    svc, _ = _service()
    ev = {
        "rawPath": "/api/trains/search",
        "requestContext": {"http": {"method": "GET"}},
        "queryStringParameters": {"from": "CNB", "to": "XYZ", "date": "2026-12-21"},
    }
    body = json.loads(dispatch(ev, svc)["body"])
    assert body["trains"][0]["train_no"] == "14003"
    assert body["trains"][0]["source"] == "railradar"
    assert body["trains"][0]["sched_arr_utc"] > body["trains"][0]["sched_dep_utc"]
    meta = svc.get_meta()
    assert meta["live_enabled"] is True and meta["live_provider"] == "railradar-live"


def test_replay_mode_env_disables_live(monkeypatch):
    monkeypatch.setenv("FOGMODE_DATA_MODE", "replay")
    monkeypatch.setenv("RAILRADAR_API_KEY", "rr_live_x")
    svc = FogModeService(store=MemoryStore(), catalog=Catalog(), allow_weather_network=False)
    assert svc.live_provider is None
    monkeypatch.delenv("FOGMODE_DATA_MODE")
    monkeypatch.delenv("RAILRADAR_API_KEY")


def test_search_falls_back_to_sample_when_key_is_rejected():
    svc, _ = _service({"/trains/between": (401, _err("UNAUTHORIZED", "Invalid API Key"))})
    ev = {
        "rawPath": "/api/trains/search",
        "requestContext": {"http": {"method": "GET"}},
        "queryStringParameters": {"from": "NDLS", "to": "CNB", "date": "2026-12-20"},
    }
    resp = dispatch(ev, svc)
    assert resp["statusCode"] == 200
    assert all(t["source"] != "railradar" for t in json.loads(resp["body"])["trains"])


def test_live_catalog_does_not_bleed_into_replay():
    from fogmode_core.models import Train, TrainStop

    svc, _ = _service()
    svc.catalog.register_train(
        Train(
            train_no="15003",
            train_name="Hydrated Live Express",
            stops=(TrainStop("CNB", 1000, 1020, None), TrainStop("BSB", 1300, None, None)),
            source="railradar",
        )
    )
    assert "15003" in svc.catalog.trains

    fog = svc.load_replay("fog_night", autoplay=False)
    jid = fog["journey"]["journey_id"]
    for _ in range(7):
        step = svc.step_replay(jid, count=1)
    alt_nos = {a["train_no"] for a in step["alternatives"]}
    assert "15003" not in alt_nos
    assert alt_nos == {"12562S", "14114S", "12382S"}
