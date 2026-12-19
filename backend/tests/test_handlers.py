"""Integration tests for API Gateway handler, MonitorLambda, fake SNS, and CloudWatch EMF."""

from __future__ import annotations

import json
from typing import Any

from fogmode_core.constants import SNS_ACTIONABLE_EVENT_TYPES
from fogmode_handlers.api import dispatch
from fogmode_handlers.monitor import run_monitor_tick
from fogmode_handlers.notify import SnsNotifier, build_emf_payload
from fogmode_handlers.service import FogModeService
from fogmode_store.memory_store import MemoryStore


class FakeSnsClient:
    def __init__(self) -> None:
        self.published: list[dict[str, Any]] = []
        self.subscriptions: list[dict[str, Any]] = []

    def publish(self, **kwargs: Any) -> dict[str, str]:
        self.published.append(kwargs)
        return {"MessageId": f"msg-{len(self.published)}"}

    def subscribe(self, **kwargs: Any) -> dict[str, str]:
        self.subscriptions.append(kwargs)
        return {"SubscriptionArn": "pending confirmation"}


def _event(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    query: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method}},
        "queryStringParameters": query or {},
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }


def _make_service() -> tuple[FogModeService, FakeSnsClient]:
    sns = FakeSnsClient()
    notifier = SnsNotifier(
        topic_arn="arn:aws:sns:ap-south-1:123456789012:fog-mode-alerts",
        client=sns,
        frontend_url="https://fogmode.example.com",
    )
    svc = FogModeService(store=MemoryStore(), notifier=notifier, allow_weather_network=False)
    return svc, sns


def test_full_api_replay_sns_ascii_and_apply_swap():
    svc, sns = _make_service()

    health = dispatch(_event("GET", "/api/health"), svc)
    assert health["statusCode"] == 200
    assert health["headers"]["Access-Control-Allow-Origin"] == "*"

    preflight = dispatch(_event("OPTIONS", "/api/journeys"), svc)
    assert preflight["statusCode"] == 204

    load = dispatch(_event("POST", "/api/replay/load", {"scenario_id": "fog_night"}), svc)
    assert load["statusCode"] == 201
    jid = json.loads(load["body"])["journey"]["journey_id"]

    # Step ticks 2..8
    for _ in range(7):
        step = dispatch(_event("POST", f"/api/journeys/{jid}/replay/step", {}), svc)
        assert step["statusCode"] == 200

    # Verify SNS fired ONLY for BLIND_SPOT and PLATFORM_SHIFT_AT_RISK, ASCII Subject!
    assert len(sns.published) == 2
    ev_types = [p["MessageAttributes"]["event_type"]["StringValue"] for p in sns.published]
    assert ev_types == ["BLIND_SPOT", "PLATFORM_SHIFT_AT_RISK"]
    for pub in sns.published:
        assert pub["Subject"].isascii()
        assert len(pub["Subject"]) <= 99
        assert pub["MessageAttributes"]["event_type"]["StringValue"] in SNS_ACTIONABLE_EVENT_TYPES
        assert "https://fogmode.example.com/journeys/" in pub["Message"]

    # Alerts inbox + JSON-body ack (no #/: path-encoding hazards)
    alerts_resp = json.loads(dispatch(_event("GET", "/api/alerts"), svc)["body"])
    assert alerts_resp["unread_count"] == 2
    first_alert = alerts_resp["alerts"][0]
    ack_resp = dispatch(
        _event(
            "POST",
            "/api/alerts/ack",
            {"journey_id": first_alert["journey_id"], "sk_ts_id": first_alert["sk_ts_id"]},
        ),
        svc,
    )
    assert ack_resp["statusCode"] == 200
    assert json.loads(ack_resp["body"])["alert"]["acknowledged_at_utc"] is not None

    # Apply 12562S backup -> SAFE, alerts resolved
    alts = json.loads(dispatch(_event("GET", f"/api/journeys/{jid}/alternatives"), svc)["body"])
    best = next(a for a in alts["alternatives"] if a["train_no"] == "12562S")
    apply_resp = dispatch(
        _event("POST", f"/api/journeys/{jid}/alternatives/{best['option_id']}/apply", {}), svc
    )
    assert apply_resp["statusCode"] == 200
    applied = json.loads(apply_resp["body"])
    assert applied["assessment"]["status"] == "SAFE"
    assert applied["resolved_alerts_count"] == 2
    # Previous train 12560S shifted to PF 10 at Tick 8 (~6% catch odds) -> excluded
    assert all(a["train_no"] != "12560S" for a in applied["alternatives"])

    # Infeasible option rejected with 409
    bad_apply = dispatch(
        _event("POST", f"/api/journeys/{jid}/alternatives/12560S:2026-12-19/apply", {}), svc
    )
    assert bad_apply["statusCode"] == 409

    # Reset clears alerts and returns to tick 1
    reset_resp = dispatch(_event("POST", f"/api/journeys/{jid}/replay/reset", {}), svc)
    assert reset_resp["statusCode"] == 200
    assert json.loads(reset_resp["body"])["journey"]["replay_tick"] == 1
    assert json.loads(dispatch(_event("GET", "/api/alerts"), svc)["body"])["alerts"] == []


def test_subscribe_applies_filter_policy_and_error_envelopes():
    svc, sns = _make_service()

    bad = dispatch(_event("POST", "/api/alerts/subscribe", {"email": "not-an-email"}), svc)
    assert bad["statusCode"] == 400
    assert json.loads(bad["body"])["error"]["code"] == "VALIDATION_ERROR"

    ok = dispatch(_event("POST", "/api/alerts/subscribe", {"email": "student@example.com"}), svc)
    assert ok["statusCode"] == 200
    assert len(sns.subscriptions) == 1
    attrs = sns.subscriptions[0]["Attributes"]
    assert attrs["FilterPolicyScope"] == "MessageAttributes"
    assert json.loads(attrs["FilterPolicy"])["event_type"] == SNS_ACTIONABLE_EVENT_TYPES

    not_found = dispatch(_event("GET", "/api/journeys/does-not-exist"), svc)
    assert not_found["statusCode"] == 404


def test_custom_journey_validation_and_search():
    svc, _ = _make_service()
    srch = dispatch(
        _event(
            "GET",
            "/api/trains/search",
            query={"from": "NDLS", "to": "CNB", "date": "2026-12-19"},
        ),
        svc,
    )
    assert srch["statusCode"] == 200
    assert len(json.loads(srch["body"])["trains"]) >= 2

    created = dispatch(
        _event(
            "POST",
            "/api/journeys",
            {
                "service_date": "2026-12-19",
                "origin": "NDLS",
                "interchange_station": "CNB",
                "destination": "BSB",
                "leg1_train_no": "12420S",
                "leg2_train_no": "12562S",
                "passenger_profile": "solo_light",
                "extra_cushion_min": 5,
            },
        ),
        svc,
    )
    assert created["statusCode"] == 201
    jid = json.loads(created["body"])["journey"]["journey_id"]
    deleted = dispatch(_event("DELETE", f"/api/journeys/{jid}"), svc)
    assert deleted["statusCode"] == 200


def test_monitor_lambda_isolates_corrupt_journey_and_emf_valid():
    svc, sns = _make_service()
    good = svc.load_replay("fog_night", autoplay=True)["journey"]
    svc.store.put_journey(
        {
            "journey_id": "bad-record",
            "scenario_id": "nonexistent_scenario",
            "autoplay": True,
            "replay_tick": 0,
            "legs": [],
            "next_eval_at_utc": "2020-01-01T00:00:00Z",
        }
    )
    # Force good journey due now
    due_good = dict(good)
    due_good["next_eval_at_utc"] = "2020-01-01T00:00:00Z"
    svc.store.put_journey(due_good)

    res = run_monitor_tick(svc, emit_emf=False)
    assert res["evaluated"] == 1
    assert res["errors"] == 1
    assert svc.store.get_journey(good["journey_id"])["replay_tick"] == 2

    emf = build_emf_payload(res["metrics"], environment="prod", timestamp_ms=1797633191000)
    assert emf["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "FogMode"
    assert emf["JourneysEvaluated"] == 1
    assert len(sns.published) == 0


def test_root_route_bad_count_and_cors_allowlist(monkeypatch):
    svc, _ = _make_service()
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://one.example,https://two.example")
    root = dispatch(
        {
            "rawPath": "/",
            "requestContext": {"http": {"method": "GET"}},
            "headers": {"origin": "https://two.example"},
        },
        svc,
    )
    assert root["statusCode"] == 200
    assert root["headers"]["Access-Control-Allow-Origin"] == "https://two.example"
    assert root["headers"]["Vary"] == "Origin"

    bad_count = dispatch(_event("POST", "/api/journeys/j1/replay/step", {"count": "abc"}), svc)
    assert bad_count["statusCode"] == 400
    assert json.loads(bad_count["body"])["error"]["code"] == "VALIDATION_ERROR"


def test_subscribe_cap_and_hash_dedupe(monkeypatch):
    svc, sns = _make_service()
    monkeypatch.setenv("MAX_PUBLIC_SUBSCRIPTIONS", "2")

    r1 = dispatch(_event("POST", "/api/alerts/subscribe", {"email": "One@Example.com"}), svc)
    assert r1["statusCode"] == 200
    # Case-insensitive repeat should NOT consume a second slot.
    r1_dup = dispatch(_event("POST", "/api/alerts/subscribe", {"email": "one@example.com"}), svc)
    assert r1_dup["statusCode"] == 200
    r2 = dispatch(_event("POST", "/api/alerts/subscribe", {"email": "two@example.com"}), svc)
    assert r2["statusCode"] == 200
    r3 = dispatch(_event("POST", "/api/alerts/subscribe", {"email": "three@example.com"}), svc)
    assert r3["statusCode"] == 429
    assert json.loads(r3["body"])["error"]["code"] == "RATE_LIMITED"
    assert len(sns.subscriptions) == 3

    # Reserved __SUBS__ item stays hidden from journeys/monitor scans and stores zero plaintext.
    assert svc.list_journeys() == []
    assert svc.store.list_due_journeys("2099-01-01T00:00:00Z") == []
    raw_reg = svc.store.get_journey("__SUBS__")
    assert raw_reg is not None
    assert len(raw_reg["hashes"]) == 2
    assert "one@example.com" not in json.dumps(raw_reg).lower()


def test_mumbai_dadar_rush_api_flow():
    svc, sns = _make_service()
    load = dispatch(
        _event("POST", "/api/replay/load", {"scenario_id": "mumbai_dadar_rush"}), svc
    )
    assert load["statusCode"] == 201
    jid = json.loads(load["body"])["journey"]["journey_id"]

    actions: list[str] = []
    for _ in range(7):
        resp = dispatch(_event("POST", f"/api/journeys/{jid}/replay/step", {}), svc)
        assert resp["statusCode"] == 200
        actions.append(json.loads(resp["body"])["decision"]["action"])

    # Step results correspond to ticks 2..8
    assert actions[1] == "SUPPRESSED_NOISE"  # Tick 3
    assert actions[4] == "BLIND_SPOT"  # Tick 6
    assert actions[5] == "PLATFORM_SHIFT_AT_RISK"  # Tick 7
    assert len(sns.published) == 2

    alts = json.loads(dispatch(_event("GET", f"/api/journeys/{jid}/alternatives"), svc)["body"])
    backup = next(a for a in alts["alternatives"] if a["train_no"] == "CR95315S")
    swapped = dispatch(
        _event("POST", f"/api/journeys/{jid}/alternatives/{backup['option_id']}/apply", {}), svc
    )
    assert swapped["statusCode"] == 200
    assert json.loads(swapped["body"])["assessment"]["status"] == "SAFE"


def test_weather_mode_toggle_on_replay():
    svc, _ = _make_service()
    load = dispatch(_event("POST", "/api/replay/load", {"scenario_id": "fog_night"}), svc)
    assert load["statusCode"] == 201
    body = json.loads(load["body"])
    jid = body["journey"]["journey_id"]
    assert body["journey"]["weather_mode"] == "preset"
    assert body["assessment"]["weather"]["source"] == "scenario-preset"

    live = dispatch(
        _event("POST", f"/api/journeys/{jid}/weather-mode", {"mode": "live"}), svc
    )
    assert live["statusCode"] == 200
    live_body = json.loads(live["body"])
    assert live_body["journey"]["weather_mode"] == "live"
    assert live_body["assessment"]["weather"]["source"] == "default-clear"

    bad = dispatch(
        _event("POST", f"/api/journeys/{jid}/weather-mode", {"mode": "stormy"}), svc
    )
    assert bad["statusCode"] == 400

    preset = dispatch(
        _event("POST", f"/api/journeys/{jid}/weather-mode", {"mode": "preset"}), svc
    )
    assert preset["statusCode"] == 200
    assert json.loads(preset["body"])["assessment"]["weather"]["source"] == "scenario-preset"
