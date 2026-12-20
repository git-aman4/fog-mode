"""API Gateway HTTP API v2 Lambda handler and pure-Python route dispatcher."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from typing import Any

from fogmode_core.constants import VERSION
from fogmode_core.time_utils import fmt_utc, now_utc
from fogmode_store.dynamo_store import DynamoStore
from fogmode_store.protocol import ConditionalUpdateError

from fogmode_handlers.service import FogModeService, ServiceError

logger = logging.getLogger(__name__)
_SERVICE: FogModeService | None = None

_RE_JOURNEY = re.compile(r"^/api/journeys/([^/]+)$")
_RE_ASSESS = re.compile(r"^/api/journeys/([^/]+)/assessment$")
_RE_ALTS = re.compile(r"^/api/journeys/([^/]+)/alternatives$")
_RE_APPLY = re.compile(r"^/api/journeys/([^/]+)/alternatives/([^/]+)/apply$")
_RE_REFRESH = re.compile(r"^/api/journeys/([^/]+)/refresh$")
_RE_STEP = re.compile(r"^/api/journeys/([^/]+)/replay/step$")
_RE_AUTO = re.compile(r"^/api/journeys/([^/]+)/replay/autoplay$")
_RE_RESET = re.compile(r"^/api/journeys/([^/]+)/replay/reset$")
_RE_WEATHER = re.compile(r"^/api/journeys/([^/]+)/weather-mode$")


def _get_default_service() -> FogModeService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = FogModeService(store=DynamoStore())
    return _SERVICE


def _cors_headers(request_origin: str | None = None) -> dict[str, str]:
    raw_allowed = os.environ.get("ALLOWED_ORIGINS", "*")
    allowed = [o.strip().rstrip("/") for o in raw_allowed.split(",") if o.strip()]
    if not allowed or "*" in allowed:
        allow_origin = "*"
    elif request_origin and request_origin.rstrip("/") in allowed:
        allow_origin = request_origin
    else:
        allow_origin = allowed[0]
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
        "Vary": "Origin",
    }


def _resp(status: int, body: dict[str, Any], request_origin: str | None = None) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": _cors_headers(request_origin),
        "body": json.dumps(body),
    }


def _err(
    status: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    request_origin: str | None = None,
) -> dict[str, Any]:
    return _resp(
        status,
        {"error": {"code": code, "message": message, "details": details or {}}},
        request_origin=request_origin,
    )


def _parse_json_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body")
    if not raw:
        return {}
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ServiceError("VALIDATION_ERROR", "Request body must be valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ServiceError("VALIDATION_ERROR", "Request body must be a JSON object.")
    return parsed


def dispatch(event: dict[str, Any], service: FogModeService) -> dict[str, Any]:
    http_ctx = (event.get("requestContext") or {}).get("http") or {}
    method = str(http_ctx.get("method") or event.get("httpMethod") or "GET").upper()
    path = str(event.get("rawPath") or event.get("path") or "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    qs = event.get("queryStringParameters") or {}

    headers_in = {str(k).lower(): str(v) for k, v in (event.get("headers") or {}).items()}
    req_origin = headers_in.get("origin")

    if method == "OPTIONS":
        return {"statusCode": 204, "headers": _cors_headers(req_origin), "body": ""}

    try:
        if method == "GET" and path == "/":
            return _resp(
                200,
                {
                    "service": "fog-mode-api",
                    "version": VERSION,
                    "health": "/api/health",
                },
                request_origin=req_origin,
            )
        if method == "GET" and path == "/api/health":
            return _resp(
                200,
                {
                    "ok": True,
                    "version": VERSION,
                    "storage_mode": service.store.mode,
                    "region": os.environ.get("AWS_REGION", "local"),
                    "now_utc": fmt_utc(now_utc()),
                    "provider": service.provider.name,
                },
                request_origin=req_origin,
            )
        if method == "GET" and path == "/api/meta":
            return _resp(200, service.get_meta())
        if method == "GET" and path == "/api/stations":
            return _resp(
                200,
                {
                    "source": service.catalog.timetable_source,
                    "stations": [s.to_dict() for s in service.catalog.station_list],
                },
            )
        if method == "GET" and path == "/api/scenarios":
            return _resp(
                200,
                {"scenarios": [s.to_summary_dict() for s in service.catalog.scenario_list]},
            )
        if method == "GET" and path == "/api/trains/search":
            frm = str(qs.get("from") or "")
            to = str(qs.get("to") or "")
            svc_date = str(qs.get("date") or "")
            want = str(qs.get("source") or ("live" if service.live_timetable else "sample"))
            trains: list[dict[str, Any]] = []
            if want == "live":
                try:
                    trains = service.search_live_trains(frm, to, svc_date)
                except ServiceError as exc:
                    if exc.code == "VALIDATION_ERROR":
                        raise
                    logger.warning("Live search unavailable (%s); using sample timetable", exc.code)
                    trains = []
            if not trains and not (want == "live" and service.live_timetable and qs.get("strict")):
                try:
                    trains = service.catalog.search_trains(frm, to, svc_date)
                except ValueError as exc:
                    raise ServiceError("VALIDATION_ERROR", str(exc)) from exc
            return _resp(200, {"trains": trains})

        if method == "POST" and path == "/api/journeys":
            return _resp(201, service.create_journey(_parse_json_body(event)))
        if method == "GET" and path == "/api/journeys":
            return _resp(200, {"journeys": service.list_journeys()})

        if method == "GET" and path == "/api/alerts":
            jid = qs.get("journey_id") or None
            unread_only = str(qs.get("unread_only", "false")).lower() == "true"
            return _resp(200, service.list_alerts(journey_id=jid, unread_only=unread_only))
        if method == "POST" and path == "/api/alerts/ack":
            body = _parse_json_body(event)
            return _resp(
                200,
                service.ack_alert(
                    str(body.get("journey_id") or ""), str(body.get("sk_ts_id") or "")
                ),
            )
        if method == "POST" and path == "/api/alerts/subscribe":
            body = _parse_json_body(event)
            return _resp(200, service.subscribe_email(body.get("email")))

        if method == "POST" and path == "/api/replay/load":
            body = _parse_json_body(event)
            res = service.load_replay(
                scenario_id=str(body.get("scenario_id") or "fog_night"),
                notify_email=body.get("notify_email"),
                autoplay=bool(body.get("autoplay", False)),
            )
            return _resp(201, res)

        m = _RE_APPLY.match(path)
        if m and method == "POST":
            return _resp(200, service.apply_alternative(m.group(1), m.group(2)))
        m = _RE_ASSESS.match(path)
        if m and method == "GET":
            return _resp(200, service.get_assessment_detail(m.group(1)))
        m = _RE_ALTS.match(path)
        if m and method == "GET":
            return _resp(200, service.get_alternatives(m.group(1)))
        m = _RE_REFRESH.match(path)
        if m and method == "POST":
            return _resp(200, service.refresh_journey(m.group(1)))
        m = _RE_STEP.match(path)
        if m and method == "POST":
            body = _parse_json_body(event)
            try:
                count_val = int(body.get("count", 1))
            except (TypeError, ValueError) as exc:
                raise ServiceError("VALIDATION_ERROR", "'count' must be an integer.") from exc
            return _resp(
                200,
                service.step_replay(m.group(1), count=count_val),
                request_origin=req_origin,
            )
        m = _RE_AUTO.match(path)
        if m and method == "POST":
            body = _parse_json_body(event)
            return _resp(200, service.set_autoplay(m.group(1), bool(body.get("enabled", False))))
        m = _RE_RESET.match(path)
        if m and method == "POST":
            return _resp(200, service.reset_replay(m.group(1)))
        m = _RE_WEATHER.match(path)
        if m and method == "POST":
            body = _parse_json_body(event)
            return _resp(
                200,
                service.set_weather_mode(m.group(1), str(body.get("mode") or "")),
                request_origin=req_origin,
            )
        m = _RE_JOURNEY.match(path)
        if m:
            if method == "GET":
                return _resp(200, service.get_journey_detail(m.group(1)))
            if method == "DELETE":
                return _resp(200, service.delete_journey(m.group(1)))

        return _err(404, "NOT_FOUND", f"No route for {method} {path}", request_origin=req_origin)
    except ServiceError as exc:
        return _err(exc.status_code, exc.code, exc.message, exc.details, request_origin=req_origin)
    except ConditionalUpdateError as exc:
        return _err(409, "CONFLICT", str(exc), request_origin=req_origin)
    except Exception:
        logger.exception("Unhandled error handling %s %s", method, path)
        return _err(
            500,
            "INTERNAL_ERROR",
            "An unexpected server error occurred.",
            request_origin=req_origin,
        )


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return dispatch(event, _get_default_service())
