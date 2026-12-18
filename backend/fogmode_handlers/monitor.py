"""EventBridge Scheduler Lambda handler running adaptive journey checks + CloudWatch EMF."""

from __future__ import annotations

import logging
from typing import Any

from fogmode_core.time_utils import fmt_utc, now_utc
from fogmode_store.dynamo_store import DynamoStore
from fogmode_store.protocol import ConditionalUpdateError

from fogmode_handlers.notify import emit_emf_metrics
from fogmode_handlers.service import FogModeService

logger = logging.getLogger(__name__)
_SERVICE: FogModeService | None = None


def _get_default_service() -> FogModeService:
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = FogModeService(store=DynamoStore())
    return _SERVICE


def run_monitor_tick(service: FogModeService, emit_emf: bool = True) -> dict[str, Any]:
    now_iso = fmt_utc(now_utc())
    due = service.store.list_due_journeys(now_iso, limit=50)
    metrics: dict[str, int] = {
        "JourneysEvaluated": 0,
        "AlertsSent": 0,
        "AlertsSuppressedNoise": 0,
        "AlertsSuppressedHysteresis": 0,
        "AlertsSuppressedCooldown": 0,
        "BlindSpotsCaught": 0,
        "PlatformShiftsCaught": 0,
    }
    errors = 0

    for journey in due:
        jid = str(journey.get("journey_id", "unknown"))
        try:
            if journey.get("scenario_id") and journey.get("autoplay"):
                sc = service.catalog.get_scenario(str(journey["scenario_id"]))
                if int(journey.get("replay_tick", 0)) < len(sc.ticks):
                    res = service.step_replay(jid, count=1)
                else:
                    service.set_autoplay(jid, False)
                    res = service.refresh_journey(jid)
            else:
                res = service.refresh_journey(jid)

            metrics["JourneysEvaluated"] += 1
            decision = res.get("decision") or {}
            action = str(decision.get("action") or "")
            if decision.get("send_sns"):
                metrics["AlertsSent"] += 1
            if action == "SUPPRESSED_NOISE":
                metrics["AlertsSuppressedNoise"] += 1
            elif action == "SUPPRESSED_HYSTERESIS":
                metrics["AlertsSuppressedHysteresis"] += 1
            elif action == "SUPPRESSED_COOLDOWN":
                metrics["AlertsSuppressedCooldown"] += 1
            elif action == "BLIND_SPOT":
                metrics["BlindSpotsCaught"] += 1
            elif action == "PLATFORM_SHIFT_AT_RISK":
                metrics["PlatformShiftsCaught"] += 1
        except ConditionalUpdateError:
            logger.info("Skipped journey %s due to concurrent tick update", jid)
        except Exception:
            errors += 1
            logger.exception("Error evaluating journey %s", jid)

    if emit_emf:
        emit_emf_metrics(metrics)

    return {
        "evaluated": metrics["JourneysEvaluated"],
        "alerts_sent": metrics["AlertsSent"],
        "errors": errors,
        "metrics": metrics,
    }


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    return run_monitor_tick(_get_default_service(), emit_emf=True)
