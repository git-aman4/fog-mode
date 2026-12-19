"""Amazon SNS alerting (ASCII-safe subjects + FilterPolicy) and CloudWatch EMF metrics."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

from fogmode_core.constants import SNS_ACTIONABLE_EVENT_TYPES
from fogmode_core.time_utils import fmt_ist, parse_utc

logger = logging.getLogger(__name__)


def _ascii_subject(text: str) -> str:
    """Amazon SNS rejects non-ASCII characters and >100-char Subjects."""
    cleaned = text.replace("—", "-").replace("→", "->").replace("·", "-")
    ascii_only = re.sub(r"[^\x20-\x7E]", "-", cleaned)
    return ascii_only[:99]


def format_sns_email(
    alert: dict[str, Any],
    journey: dict[str, Any],
    assessment: dict[str, Any],
    top_alt: dict[str, Any] | None,
    suppressed_count: int,
    frontend_url: str = "",
) -> tuple[str, str]:
    ev = str(alert["event_type"])
    hub = str(journey["interchange_station"])
    leg1 = journey["legs"][0]
    leg2 = journey["legs"][1]
    t1 = leg1["train_no"]
    pmiss_pct = round(float(assessment["p_miss"]) * 100)
    unc = assessment["uncertainty"]
    xfer = assessment["transfer"]
    weather = assessment["weather"]
    age = unc.get("age_min")

    if ev == "BLIND_SPOT":
        raw_subj = (
            f"[Fog Mode] Blind Spot: {t1} silent {age or 0:.0f}m - {pmiss_pct}% risk at {hub}"
        )
    elif ev == "PLATFORM_SHIFT_AT_RISK":
        raw_subj = (
            f"[Fog Mode] Platform Shift at {hub}: "
            f"PF {xfer.get('pf_arr') or '?'}->{xfer.get('pf_dep') or '?'} ({pmiss_pct}% risk)"
        )
    elif ev == "RECOVERED":
        raw_subj = f"[Fog Mode] Recovered: {hub} connection back to SAFE"
    else:
        raw_subj = f"[Fog Mode] {ev}: {pmiss_pct}% miss risk at {hub} ({t1})"

    subject = _ascii_subject(raw_subj)
    mu_arr_ist = fmt_ist(parse_utc(unc["mu_arr_utc"]), include_date=True)
    dep2_ist = fmt_ist(parse_utc(leg2["sched_dep_utc"]), include_date=True)
    buf_p50 = assessment.get("buffer_p50_min")
    buf_p10 = assessment.get("buffer_p10_min")
    countdown = assessment.get("decision_countdown_min")

    lines = [
        f"Route: {journey['origin']} -> {hub} -> {journey['destination']}",
        f"Trains: Leg 1 {leg1['train_no']} ({leg1['train_name']}) | "
        f"Leg 2 {leg2['train_no']} ({leg2['train_name']})",
        f"Event: {ev} ({alert['severity']})",
        "",
        f"Miss risk: {pmiss_pct}%",
        f"Expected arrival ({hub}): {mu_arr_ist} (+/- {unc['sigma_arr_min']:.1f}m sigma)",
        f"Leg 2 departure ({hub}): {dep2_ist}",
        f"Transfer model: PF {xfer.get('pf_arr') or '?'} -> PF {xfer.get('pf_dep') or '?'} "
        f"({xfer['p50_min']:.1f}m typical, {xfer['p90_min']:.1f}m P90)",
        (
            f"Buffer: P50 {buf_p50:+.1f}m | P10 {buf_p10:+.1f}m"
            if buf_p50 is not None and buf_p10 is not None
            else "Buffer: unavailable"
        ),
        f"Data quality: {unc['data_quality']} | Weather: {weather['fog_label']} "
        f"(source: {weather['source']})",
        "",
        f"Why Fog Mode sent this: {alert['message']}",
        f"Earlier blips/oscillations suppressed on this trip: {suppressed_count}",
    ]
    if top_alt is not None:
        alt_dep_ist = fmt_ist(parse_utc(top_alt["dep_utc"]), include_date=True)
        lines.extend(
            [
                "",
                f"Top backup train: {top_alt['train_no']} ({top_alt['train_name']})",
                f"Departs {hub} at {alt_dep_ist} · PF {top_alt.get('platform') or '?'} · "
                f"{round(float(top_alt['p_catch']) * 100)}% catch odds",
            ]
        )
    if countdown is not None:
        lines.append(f"Decision countdown to reliable backup: {countdown:.0f} min")

    if frontend_url:
        base = frontend_url.rstrip("/")
        lines.extend(["", f"Open dashboard: {base}/journeys/{journey['journey_id']}"])

    provenance = "SIMULATED REPLAY" if alert.get("is_simulated") else "LIVE FEED"
    lines.extend(
        [
            "",
            f"--- Data Provenance: [{provenance}] · Timetable: [CURATED-SAMPLE] ---",
            "Weather visibility powered by Open-Meteo (CC BY 4.0) when live.",
        ]
    )
    return subject, "\n".join(lines)


class SnsNotifier:
    def __init__(
        self,
        topic_arn: str | None = None,
        client: Any | None = None,
        frontend_url: str | None = None,
    ) -> None:
        self.topic_arn = topic_arn if topic_arn is not None else os.environ.get("SNS_TOPIC_ARN", "")
        self.frontend_url = (
            frontend_url if frontend_url is not None else os.environ.get("FRONTEND_URL", "")
        )
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3  # preinstalled in AWS Lambda Python 3.11 runtime

            self._client = boto3.client("sns")
        return self._client

    def publish_alert(
        self,
        alert: dict[str, Any],
        journey: dict[str, Any],
        assessment: dict[str, Any],
        top_alt: dict[str, Any] | None,
        suppressed_count: int,
    ) -> str:
        subject, body = format_sns_email(
            alert=alert,
            journey=journey,
            assessment=assessment,
            top_alt=top_alt,
            suppressed_count=suppressed_count,
            frontend_url=self.frontend_url,
        )
        if not self.topic_arn:
            logger.info("SNS dry-run subject=%s", subject)
            return "local-dry-run"
        resp = self._get_client().publish(
            TopicArn=self.topic_arn,
            Subject=subject,
            Message=body,
            MessageAttributes={
                "event_type": {"DataType": "String", "StringValue": str(alert["event_type"])},
                "severity": {"DataType": "String", "StringValue": str(alert["severity"])},
                "channel_tier": {"DataType": "String", "StringValue": "SNS_PUSH"},
            },
        )
        return str(resp.get("MessageId", "sent"))

    def subscribe_email(self, email: str) -> dict[str, Any]:
        if not self.topic_arn:
            return {
                "status": "pending_confirmation",
                "email": email,
                "topic_configured": False,
                "message": (
                    "Local dry-run mode (no SNS_TOPIC_ARN configured). "
                    "Once deployed to AWS, AWS will email a confirmation link "
                    "(check Spam/Promotions)."
                ),
            }
        policy = json.dumps({"event_type": SNS_ACTIONABLE_EVENT_TYPES})
        self._get_client().subscribe(
            TopicArn=self.topic_arn,
            Protocol="email",
            Endpoint=email,
            Attributes={
                "FilterPolicyScope": "MessageAttributes",
                "FilterPolicy": policy,
            },
        )
        return {
            "status": "pending_confirmation",
            "email": email,
            "topic_configured": True,
            "message": (
                "Subscription request sent via Amazon SNS with actionable-event filter policy. "
                "Click the confirmation link in your email (check Spam/Promotions)."
            ),
        }


def build_emf_payload(
    metrics: dict[str, int],
    environment: str | None = None,
    timestamp_ms: int | None = None,
) -> dict[str, Any]:
    env = environment or os.environ.get("ENVIRONMENT", "prod")
    metric_defs = [
        {"Name": "JourneysEvaluated", "Unit": "Count"},
        {"Name": "AlertsSent", "Unit": "Count"},
        {"Name": "AlertsSuppressedNoise", "Unit": "Count"},
        {"Name": "AlertsSuppressedHysteresis", "Unit": "Count"},
        {"Name": "AlertsSuppressedCooldown", "Unit": "Count"},
        {"Name": "BlindSpotsCaught", "Unit": "Count"},
        {"Name": "PlatformShiftsCaught", "Unit": "Count"},
    ]
    payload: dict[str, Any] = {
        "_aws": {
            "Timestamp": timestamp_ms if timestamp_ms is not None else int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": "FogMode",
                    "Dimensions": [["Environment"]],
                    "Metrics": metric_defs,
                }
            ],
        },
        "Environment": env,
    }
    for m in metric_defs:
        payload[m["Name"]] = int(metrics.get(m["Name"], 0))
    return payload


def emit_emf_metrics(metrics: dict[str, int], environment: str | None = None) -> str:
    line = json.dumps(build_emf_payload(metrics, environment=environment), separators=(",", ":"))
    # Intentional stdout JSON: AWS CloudWatch automatically ingests EMF log lines as metrics.
    print(line, flush=True)
    return line
