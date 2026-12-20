"""Shared application service orchestrating Catalog, Store, Provider, Weather, and SNS."""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from datetime import datetime
from typing import Any

from fogmode_core.baseline import compute_naive_tick, run_scenario_baseline_comparison
from fogmode_core.catalog import Catalog, get_default_catalog
from fogmode_core.constants import (
    ALLOWED_EXTRA_CUSHIONS,
    BLIND_SPOT_MIN_PMISS,
    DATA_SOURCE_TIMETABLE,
    EVAL_INTERVAL_ACTIVE_MIN,
    EVAL_INTERVAL_LIVE_ACTIVE_MIN,
    EVAL_INTERVAL_LIVE_SAFE_MIN,
    EVAL_INTERVAL_SAFE_MIN,
    LIVE_POLL_LEAD_MIN,
    LIVE_POLL_TAIL_MIN,
    MAX_EMAIL_LEN,
    MAX_LABEL_LEN,
    MOBILITY_LABELS,
    MOBILITY_MULTIPLIERS,
    THRESH_CRITICAL,
    THRESH_HIGH_RISK,
    THRESH_MISSED,
    THRESH_WATCH,
    WEATHER_SOURCE_OPEN_METEO,
)
from fogmode_core.engine import evaluate_journey
from fogmode_core.gating import reset_state_for_applied_alternative
from fogmode_core.models import (
    AlertState,
    LegSnapshot,
    Observation,
    WeatherReading,
    make_live_train_key,
    make_replay_train_key,
)
from fogmode_core.time_utils import (
    add_minutes,
    default_replay_service_date,
    expand_stop_utc,
    fmt_utc,
    fmt_utc_compact,
    now_utc,
    parse_service_date,
    parse_utc,
)
from fogmode_core.weather import get_weather_for_station
from fogmode_providers.railradar_client import (
    RailRadarAuthError,
    RailRadarClient,
    RailRadarError,
    RailRadarNotFound,
)
from fogmode_providers.railradar_provider import RailRadarProvider
from fogmode_providers.railradar_timetable import LiveTimetable, hydrate_catalog
from fogmode_providers.replay_provider import ReplayFogProvider
from fogmode_store.protocol import JourneyStore

from fogmode_handlers.notify import SnsNotifier

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SUBS_REGISTRY_ID = "__SUBS__"
DEFAULT_MAX_PUBLIC_SUBSCRIPTIONS = 15


def _max_public_subscriptions() -> int:
    raw = os.environ.get("MAX_PUBLIC_SUBSCRIPTIONS", str(DEFAULT_MAX_PUBLIC_SUBSCRIPTIONS))
    try:
        return max(0, int(str(raw).strip()))
    except ValueError:
        return DEFAULT_MAX_PUBLIC_SUBSCRIPTIONS


class ServiceError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def validate_email(email: str | None) -> str | None:
    if email is None or not str(email).strip():
        return None
    cleaned = str(email).strip()
    if len(cleaned) > MAX_EMAIL_LEN or not EMAIL_RE.match(cleaned):
        raise ServiceError("VALIDATION_ERROR", "Enter a valid email address.")
    return cleaned


def _dict_to_leg(raw: dict[str, Any]) -> LegSnapshot:
    return LegSnapshot(
        train_no=str(raw["train_no"]),
        train_name=str(raw["train_name"]),
        from_station=str(raw["from_station"]),
        to_station=str(raw["to_station"]),
        service_date=str(raw["service_date"]),
        sched_dep_utc=str(raw["sched_dep_utc"]),
        sched_arr_utc=str(raw["sched_arr_utc"]),
        scheduled_platform=int(raw["scheduled_platform"])
        if raw.get("scheduled_platform") is not None
        else None,
    )


def _dict_to_obs(raw: dict[str, Any]) -> Observation:
    return Observation(
        train_key=str(raw["train_key"]),
        observed_at_utc=str(raw["observed_at_utc"]),
        delay_min=float(raw["delay_min"]),
        platform=int(raw["platform"]) if raw.get("platform") is not None else None,
        cancelled=bool(raw.get("cancelled", False)),
        provider=str(raw.get("provider", "replay-sim")),
        is_simulated=bool(raw.get("is_simulated", True)),
        fog_visibility_m=(
            float(raw["fog_visibility_m"]) if raw.get("fog_visibility_m") is not None else None
        ),
        fog_source=str(raw.get("fog_source", "default-clear")),
    )


def _dict_to_state(journey_id: str, raw: dict[str, Any] | None) -> AlertState:
    if raw is None:
        return AlertState(journey_id=journey_id)
    return AlertState(
        journey_id=journey_id,
        connection_index=int(raw.get("connection_index", 0)),
        last_band=str(raw.get("last_band", "SAFE")),
        pending_lower_count=int(raw.get("pending_lower_count", 0)),
        last_alert_sent_at_utc=raw.get("last_alert_sent_at_utc"),
        last_alert_band=raw.get("last_alert_band"),
        last_pf_arr=int(raw["last_pf_arr"]) if raw.get("last_pf_arr") is not None else None,
        last_pf_dep=int(raw["last_pf_dep"]) if raw.get("last_pf_dep") is not None else None,
        blind_spot_sent=bool(raw.get("blind_spot_sent", False)),
        ever_alerted=bool(raw.get("ever_alerted", False)),
        decision_log=tuple(raw.get("decision_log", ())),
    )


class FogModeService:
    def __init__(
        self,
        store: JourneyStore,
        notifier: SnsNotifier | None = None,
        catalog: Catalog | None = None,
        allow_weather_network: bool | None = None,
        live_provider: RailRadarProvider | None = None,
    ) -> None:
        self.store = store
        self.catalog = catalog or get_default_catalog()
        # Isolated curated catalog so hydrated RailRadar trains never bleed into replays.
        self._sample_catalog = Catalog(self.catalog.data_dir)
        self.provider = ReplayFogProvider(self._sample_catalog)
        # Live RailRadar feed: on when a key is configured (or a provider is injected) unless
        # FOGMODE_DATA_MODE=replay forces the simulator-only demo.
        self.live_provider: RailRadarProvider | None = None
        self.live_timetable: LiveTimetable | None = None
        mode = os.environ.get("FOGMODE_DATA_MODE", "auto").strip().lower()
        if mode != "replay":
            cand = live_provider or RailRadarProvider(RailRadarClient())
            if cand.configured:
                self.live_provider = cand
                self.live_timetable = LiveTimetable(cand.client, self.catalog)
        self.notifier = notifier or SnsNotifier()
        if allow_weather_network is None:
            env_flag = os.environ.get("ENABLE_OPEN_METEO", "1").strip().lower()
            self.allow_weather_network = env_flag not in ("0", "false", "no")
        else:
            self.allow_weather_network = allow_weather_network

    @staticmethod
    def _is_live(journey: dict[str, Any]) -> bool:
        return journey.get("data_mode") == "live"

    def _catalog_for(self, journey: dict[str, Any]) -> Catalog:
        return self.catalog if self._is_live(journey) else self._sample_catalog

    def _train_key(self, journey: dict[str, Any], leg: LegSnapshot) -> str:
        if self._is_live(journey):
            return make_live_train_key(leg.train_no, leg.service_date)
        return make_replay_train_key(leg.train_no, leg.service_date, journey["journey_id"])

    def _in_poll_window(self, leg: LegSnapshot, wall: datetime) -> bool:
        """Only spend API quota while the Leg 1 train can plausibly be tracked."""
        start = add_minutes(parse_utc(leg.sched_dep_utc), -LIVE_POLL_LEAD_MIN)
        end = add_minutes(parse_utc(leg.sched_arr_utc), LIVE_POLL_TAIL_MIN)
        return start <= wall <= end

    def _poll_live(self, journey: dict[str, Any], eval_dt: datetime) -> None:
        if self.live_provider is None:
            return
        leg1 = _dict_to_leg(journey["legs"][0])
        if not self._in_poll_window(leg1, now_utc()):
            return
        obs = self.live_provider.fetch_observation(
            leg1.train_no,
            leg1.service_date,
            self._train_key(journey, leg1),
            eval_dt,
            station_code=leg1.to_station,
        )
        if obs is not None:
            self.store.put_observation(obs.to_dict())

    def _weather_for(
        self, journey: dict[str, Any], eval_dt: datetime
    ) -> WeatherReading:
        hub = self.catalog.get_station(str(journey["interchange_station"]))
        vis_override: float | None = None
        if journey.get("scenario_id") and journey.get("weather_mode", "preset") != "live":
            sc = self.catalog.get_scenario(str(journey["scenario_id"]))
            vis_override = sc.fog_visibility_m
        return get_weather_for_station(
            station=hub,
            now_utc=eval_dt,
            cache_get=self.store.get_weather_cache,
            cache_set=self.store.put_weather_cache,
            scenario_override_vis_m=vis_override,
            allow_network=self.allow_weather_network,
        )

    def _eval_clock(
        self, journey: dict[str, Any], override_now: datetime | None = None
    ) -> datetime:
        if override_now is not None:
            return override_now
        sc_id = journey.get("scenario_id")
        tick_no = int(journey.get("replay_tick", 0))
        if sc_id and tick_no >= 1:
            sc = self.catalog.get_scenario(str(sc_id))
            idx = min(tick_no, len(sc.ticks)) - 1
            sched_arr = parse_utc(str(journey["legs"][0]["sched_arr_utc"]))
            return add_minutes(sched_arr, sc.ticks[idx].eval_rel_min)
        return now_utc()

    def _pf_dep_override(self, journey: dict[str, Any]) -> int | None:
        """Use scenario tick's PF override unless user already swapped away from scenario Leg 2."""
        sc_id = journey.get("scenario_id")
        tick_no = int(journey.get("replay_tick", 0))
        if not sc_id or tick_no < 1:
            return None
        sc = self.catalog.get_scenario(str(sc_id))
        if str(journey["legs"][1]["train_no"]) != sc.leg2_train_no:
            return None
        idx = min(tick_no, len(sc.ticks)) - 1
        return sc.ticks[idx].pf_dep

    def _alt_platform_overrides(self, journey: dict[str, Any]) -> dict[str, int] | None:
        """Keep scenario Leg 2's live shifted platform accurate in backup list after swapping."""
        sc_id = journey.get("scenario_id")
        tick_no = int(journey.get("replay_tick", 0))
        if not sc_id or tick_no < 1:
            return None
        sc = self.catalog.get_scenario(str(sc_id))
        idx = min(tick_no, len(sc.ticks)) - 1
        pf_dep = sc.ticks[idx].pf_dep
        return {sc.leg2_train_no: pf_dep} if pf_dep is not None else None

    def _build_read_view(
        self, journey: dict[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
        leg1 = _dict_to_leg(journey["legs"][0])
        leg2 = _dict_to_leg(journey["legs"][1])
        cat = self._catalog_for(journey)
        hub = cat.get_station(str(journey["interchange_station"]))
        eval_dt = self._eval_clock(journey)
        weather = self._weather_for(journey, eval_dt)
        tk1 = self._train_key(journey, leg1)
        obs_list = [_dict_to_obs(r) for r in self.store.list_observations(tk1)]
        state = _dict_to_state(
            str(journey["journey_id"]), self.store.get_alert_state(journey["journey_id"])
        )
        assessment, alts, _, _ = evaluate_journey(
            catalog=cat,
            state=state,
            leg1=leg1,
            leg2=leg2,
            interchange=hub,
            destination_code=str(journey["destination"]),
            leg1_observations=obs_list,
            leg2_observations=[],
            profile=str(journey["passenger_profile"]),
            extra_cushion_min=int(journey["extra_cushion_min"]),
            weather=weather,
            now_utc=eval_dt,
            pf_dep_override=self._pf_dep_override(journey),
            alt_platform_overrides=self._alt_platform_overrides(journey),
        )
        return assessment.to_dict(), [a.to_dict() for a in alts], state.to_dict()

    def _persist_evaluation(
        self,
        journey: dict[str, Any],
        eval_dt: datetime,
        tick: int | None = None,
        pf_dep_override: int | None = None,
        expected_tick_for_lock: int | None = None,
    ) -> dict[str, Any]:
        jid = str(journey["journey_id"])
        leg1 = _dict_to_leg(journey["legs"][0])
        leg2 = _dict_to_leg(journey["legs"][1])
        cat = self._catalog_for(journey)
        hub = cat.get_station(str(journey["interchange_station"]))
        weather = self._weather_for(journey, eval_dt)
        tk1 = self._train_key(journey, leg1)
        obs_list = [_dict_to_obs(r) for r in self.store.list_observations(tk1)]
        state = _dict_to_state(jid, self.store.get_alert_state(jid))
        naive_action, _ = compute_naive_tick(obs_list, leg1, leg2, eval_dt)

        assessment, alts, next_state, decision = evaluate_journey(
            catalog=cat,
            state=state,
            leg1=leg1,
            leg2=leg2,
            interchange=hub,
            destination_code=str(journey["destination"]),
            leg1_observations=obs_list,
            leg2_observations=[],
            profile=str(journey["passenger_profile"]),
            extra_cushion_min=int(journey["extra_cushion_min"]),
            weather=weather,
            now_utc=eval_dt,
            pf_dep_override=pf_dep_override,
            alt_platform_overrides=self._alt_platform_overrides(journey),
            tick=tick,
            naive_action=naive_action,
        )

        wall_now = now_utc()
        is_live = self._is_live(journey)
        active_min = EVAL_INTERVAL_LIVE_ACTIVE_MIN if is_live else EVAL_INTERVAL_ACTIVE_MIN
        safe_min = EVAL_INTERVAL_LIVE_SAFE_MIN if is_live else EVAL_INTERVAL_SAFE_MIN
        cadence_min = (
            active_min
            if assessment.status != "SAFE" or bool(journey.get("autoplay"))
            else safe_min
        )
        updated_journey = dict(journey)
        updated_journey["status"] = assessment.status
        updated_journey["p_miss"] = assessment.p_miss
        updated_journey["data_quality"] = assessment.uncertainty.data_quality
        updated_journey["updated_at_utc"] = fmt_utc(wall_now)
        updated_journey["next_eval_at_utc"] = fmt_utc(add_minutes(wall_now, cadence_min))

        if expected_tick_for_lock is not None:
            self.store.put_journey_if_tick_matches(updated_journey, expected_tick_for_lock)
        else:
            self.store.put_journey(updated_journey)

        self.store.put_alert_state(next_state.to_dict())

        alert_created: dict[str, Any] | None = None
        if decision.send_sns and decision.event_type is not None:
            alert_id = uuid.uuid4().hex[:8]
            ts_iso = fmt_utc(eval_dt)
            sk_ts_id = f"{fmt_utc_compact(eval_dt)}_{alert_id}"
            suppressed_count = sum(
                1
                for entry in next_state.decision_log
                if entry.get("action")
                in ("SUPPRESSED_NOISE", "SUPPRESSED_HYSTERESIS", "SUPPRESSED_COOLDOWN")
            )
            alert_record: dict[str, Any] = {
                "journey_id": jid,
                "sk_ts_id": sk_ts_id,
                "alert_id": alert_id,
                "event_type": decision.event_type,
                "severity": decision.severity,
                "station": hub.code,
                "p_miss": assessment.p_miss,
                "buffer_p50_min": assessment.buffer_p50_min,
                "buffer_p10_min": assessment.buffer_p10_min,
                "data_quality": assessment.uncertainty.data_quality,
                "message": decision.reason,
                "sns_message_id": "",
                "acknowledged_at_utc": None,
                "resolved_at_utc": None,
                "is_simulated": not self._is_live(journey),
                "created_at_utc": ts_iso,
            }
            top_alt = alts[0].to_dict() if alts else None
            msg_id = self.notifier.publish_alert(
                alert=alert_record,
                journey=updated_journey,
                assessment=assessment.to_dict(),
                top_alt=top_alt,
                suppressed_count=suppressed_count,
            )
            alert_record["sns_message_id"] = msg_id
            self.store.put_alert(alert_record)
            alert_created = alert_record

        return {
            "journey": updated_journey,
            "assessment": assessment.to_dict(),
            "alternatives": [a.to_dict() for a in alts],
            "decision": decision.to_dict(),
            "alert_state": next_state.to_dict(),
            "alert_created": alert_created,
        }

    def get_meta(self) -> dict[str, Any]:
        return {
            "provider": self.provider.name,
            "is_simulated": self.provider.is_simulated,
            "live_enabled": self.live_provider is not None,
            "live_provider": self.live_provider.name if self.live_provider else None,
            "live_attribution": (
                "Live train data by RailRadar (railradar.in), crowd-sourced GPS; "
                "independent of Indian Railways."
                if self.live_provider
                else None
            ),
            "timetable_source": DATA_SOURCE_TIMETABLE,
            "weather_source": WEATHER_SOURCE_OPEN_METEO,
            "weather_attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
            "thresholds": {
                "watch": THRESH_WATCH,
                "high_risk": THRESH_HIGH_RISK,
                "critical": THRESH_CRITICAL,
                "missed": THRESH_MISSED,
                "blind_spot_min_pmiss": BLIND_SPOT_MIN_PMISS,
            },
            "mobility_profiles": [
                {"id": k, "label": MOBILITY_LABELS[k], "multiplier": v}
                for k, v in MOBILITY_MULTIPLIERS.items()
            ],
            "extra_cushions": list(ALLOWED_EXTRA_CUSHIONS),
            "disclaimer": self.catalog.timetable_disclaimer,
            "scenarios": [s.to_summary_dict() for s in self.catalog.scenario_list],
        }

    def create_journey(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            service_date = parse_service_date(str(payload["service_date"])).isoformat()
            origin = str(payload["origin"]).upper().strip()
            hub = str(payload["interchange_station"]).upper().strip()
            dest = str(payload["destination"]).upper().strip()
            leg1_no = str(payload["leg1_train_no"]).upper().strip()
            leg2_no = str(payload["leg2_train_no"]).upper().strip()
            profile = str(payload.get("passenger_profile", "solo_light"))
            extra = int(payload.get("extra_cushion_min", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ServiceError("VALIDATION_ERROR", f"Invalid journey fields: {exc}") from exc

        if profile not in MOBILITY_MULTIPLIERS:
            raise ServiceError("VALIDATION_ERROR", f"Invalid passenger_profile '{profile}'.")
        if extra not in ALLOWED_EXTRA_CUSHIONS:
            raise ServiceError(
                "VALIDATION_ERROR",
                f"extra_cushion_min must be one of {ALLOWED_EXTRA_CUSHIONS}.",
            )
        if origin == hub or hub == dest or origin == dest:
            raise ServiceError(
                "VALIDATION_ERROR", "Origin, interchange, and destination must be distinct."
            )
        email = validate_email(payload.get("notify_email"))
        label_raw = str(payload.get("label") or f"{origin} -> {hub} -> {dest}").strip()
        label = label_raw[:MAX_LABEL_LEN]

        # Real train numbers (not in the curated sample) go through RailRadar when it is enabled.
        wants_live = payload.get("data_mode") == "live" or (
            payload.get("data_mode") != "sample"
            and (leg1_no not in self.catalog.trains or leg2_no not in self.catalog.trains)
            and (leg1_no not in self.catalog._curated_train_nos)
        )
        data_mode = "sample"
        live_blob: dict[str, Any] | None = None
        if wants_live:
            if self.live_timetable is None:
                raise ServiceError(
                    "LIVE_DATA_DISABLED",
                    "Live Rail Radar data is not configured (set RAILRADAR_API_KEY), and "
                    "these train numbers are not in the curated sample timetable.",
                    status_code=400,
                )
            try:
                leg1, leg2, live_blob = self.live_timetable.build_legs(
                    origin, hub, dest, leg1_no, leg2_no, service_date
                )
            except RailRadarNotFound as exc:
                raise ServiceError("VALIDATION_ERROR", f"Rail Radar: {exc}") from exc
            except RailRadarAuthError as exc:
                raise ServiceError(
                    "LIVE_DATA_AUTH", "Rail Radar rejected the API key.", status_code=502
                ) from exc
            except RailRadarError as exc:
                raise ServiceError(
                    "LIVE_DATA_UNAVAILABLE",
                    f"Rail Radar is unavailable right now: {exc}",
                    status_code=503,
                ) from exc
            except ValueError as exc:
                raise ServiceError("VALIDATION_ERROR", str(exc)) from exc
            data_mode = "live"
        else:
            try:
                leg1 = self.catalog.build_leg_snapshot(leg1_no, origin, hub, service_date)
                leg2 = self.catalog.build_leg_snapshot(leg2_no, hub, dest, service_date)
            except ValueError as exc:
                raise ServiceError("VALIDATION_ERROR", str(exc)) from exc

        if parse_utc(leg2.sched_dep_utc) <= parse_utc(leg1.sched_arr_utc):
            raise ServiceError(
                "VALIDATION_ERROR",
                f"Leg 2 ({leg2.train_no}) departs before Leg 1 ({leg1.train_no}) arrives at {hub}.",
            )

        wall = now_utc()
        jid = uuid.uuid4().hex[:10]
        journey: dict[str, Any] = {
            "journey_id": jid,
            "label": label,
            "origin": origin,
            "interchange_station": hub,
            "destination": dest,
            "service_date": service_date,
            "passenger_profile": profile,
            "extra_cushion_min": extra,
            "legs": [leg1.to_dict(), leg2.to_dict()],
            "status": "UNKNOWN",
            "p_miss": 0.0,
            "data_quality": "NO_DATA",
            "scenario_id": None,
            "data_mode": data_mode,
            "weather_mode": "live",
            "replay_tick": 0,
            "autoplay": False,
            "notify_email": email,
            "created_at_utc": fmt_utc(wall),
            "updated_at_utc": fmt_utc(wall),
            "next_eval_at_utc": fmt_utc(add_minutes(wall, EVAL_INTERVAL_ACTIVE_MIN)),
        }
        if live_blob is not None:
            journey["live_catalog"] = live_blob
        self.store.put_journey(journey)
        tk1 = self._train_key(journey, leg1)
        if data_mode == "live":
            try:  # Fetch a real reading if trackable; else stay honest (NO_DATA).
                self._poll_live(journey, wall)
            except RailRadarAuthError as exc:
                self.store.delete_journey(jid)
                raise ServiceError(
                    "LIVE_DATA_AUTH", "Rail Radar rejected the API key.", status_code=502
                ) from exc
        else:
            # Seed one honest initial observation so sample trips render cleanly.
            init_obs = self.provider.fetch_observation(leg1.train_no, leg1.service_date, tk1, wall)
            if init_obs is not None:
                self.store.put_observation(init_obs.to_dict())
        result = self._persist_evaluation(journey, wall)
        return {
            "journey": result["journey"],
            "assessment": result["assessment"],
            "alternatives": result["alternatives"],
        }

    def search_live_trains(self, frm: str, to: str, service_date: str) -> list[dict[str, Any]]:
        """Real trains between two stations on a date (RailRadar `trains/between`)."""
        if self.live_timetable is None:
            raise ServiceError(
                "LIVE_DATA_DISABLED", "Live Rail Radar data is not configured.", status_code=400
            )
        try:
            bd = parse_service_date(service_date)
            frm, to = frm.upper().strip(), to.upper().strip()
            if not frm or not to or frm == to:
                raise ValueError("Provide two different station codes.")
            data = self.live_timetable.client.trains_between(frm, to, bd.isoformat())
        except ValueError as exc:
            raise ServiceError("VALIDATION_ERROR", str(exc)) from exc
        except RailRadarNotFound as exc:
            raise ServiceError("VALIDATION_ERROR", f"Rail Radar: {exc}") from exc
        except RailRadarAuthError as exc:
            raise ServiceError(
                "LIVE_DATA_AUTH", "Rail Radar rejected the API key.", status_code=502
            ) from exc
        except RailRadarError as exc:
            raise ServiceError(
                "LIVE_DATA_UNAVAILABLE", f"Rail Radar is unavailable: {exc}", status_code=503
            ) from exc
        out: list[dict[str, Any]] = []
        for row in (data or {}).get("trains", []):
            try:
                hh, mm = str(row["from"]["departure"]).split(":")[:2]
                dep = expand_stop_utc(bd.isoformat(), int(hh) * 60 + int(mm))
                dur = int(row.get("duration") or 0)
                arr = add_minutes(dep, dur)
            except (KeyError, ValueError, TypeError):
                continue
            out.append(
                {
                    "train_no": str(row["train"]["number"]),
                    "train_name": str(row["train"].get("name", "")),
                    "from_station": frm,
                    "to_station": to,
                    "service_date": bd.isoformat(),
                    "sched_dep_utc": fmt_utc(dep),
                    "sched_arr_utc": fmt_utc(arr),
                    "platform": None,
                    "arrival_platform": None,
                    "duration_min": dur,
                    "source": "railradar",
                }
            )
        out.sort(key=lambda r: r["sched_dep_utc"])
        return out

    def list_journeys(self) -> list[dict[str, Any]]:
        return self.store.list_journeys()

    def get_journey_or_404(self, journey_id: str) -> dict[str, Any]:
        journey = self.store.get_journey(journey_id)
        if journey is None:
            raise ServiceError("NOT_FOUND", f"Journey '{journey_id}' not found.", status_code=404)
        hydrate_catalog(self.catalog, journey.get("live_catalog"))
        return journey

    def get_journey_detail(self, journey_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        assessment, alts, _ = self._build_read_view(journey)
        return {"journey": journey, "assessment": assessment, "alternatives": alts}

    def delete_journey(self, journey_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        if journey.get("scenario_id"):
            leg1 = _dict_to_leg(journey["legs"][0])
            self.store.delete_observations(self._train_key(journey, leg1))
        self.store.delete_journey(journey_id)
        return {"deleted": True, "journey_id": journey_id}

    def get_baseline_comparison(self, journey: dict[str, Any]) -> dict[str, Any] | None:
        sc_id = journey.get("scenario_id")
        if not sc_id:
            return None
        sc = self._sample_catalog.get_scenario(str(sc_id))
        leg1 = _dict_to_leg(journey["legs"][0])
        leg2 = self._sample_catalog.build_leg_snapshot(
            sc.leg2_train_no, sc.interchange_station, sc.destination, leg1.service_date
        )
        hub = self._sample_catalog.get_station(sc.interchange_station)
        eval_dt = self._eval_clock(journey)
        weather = self._weather_for(journey, eval_dt)
        up_to = max(1, int(journey.get("replay_tick", 1)))
        comp = run_scenario_baseline_comparison(
            catalog=self._sample_catalog,
            scenario=sc,
            leg1=leg1,
            leg2=leg2,
            interchange=hub,
            destination_code=sc.destination,
            weather=weather,
            up_to_tick=up_to,
            journey_id=str(journey["journey_id"]),
        )
        return comp.to_dict()

    def get_assessment_detail(self, journey_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        assessment, alts, state = self._build_read_view(journey)
        alerts = self.store.list_alerts(journey_id=journey_id)
        return {
            "journey": journey,
            "assessment": assessment,
            "alternatives": alts,
            "alert_state": state,
            "baseline_comparison": self.get_baseline_comparison(journey),
            "alerts": alerts,
        }

    def get_alternatives(self, journey_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        assessment, alts, _ = self._build_read_view(journey)
        return {
            "journey_id": journey_id,
            "interchange_station": journey["interchange_station"],
            "decision_countdown_min": assessment["decision_countdown_min"],
            "alternatives": alts,
        }

    def apply_alternative(self, journey_id: str, option_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        if ":" not in option_id:
            raise ServiceError("VALIDATION_ERROR", "Invalid option_id format.")
        train_no, svc_date = option_id.split(":", 1)
        try:
            parse_service_date(svc_date)
            new_leg2 = self.catalog.build_leg_snapshot(
                train_no,
                str(journey["interchange_station"]),
                str(journey["destination"]),
                svc_date,
            )
        except ValueError as exc:
            raise ServiceError("CONFLICT", str(exc), status_code=409) from exc

        _, alts, state_dict = self._build_read_view(journey)
        match = next((a for a in alts if a["option_id"] == option_id), None)
        if match is None:
            raise ServiceError(
                "CONFLICT",
                f"Option '{option_id}' is no longer feasible for current arrival uncertainty.",
                status_code=409,
            )

        eval_dt = self._eval_clock(journey)
        reset_state = reset_state_for_applied_alternative(
            state=_dict_to_state(journey_id, state_dict),
            new_pf_dep=new_leg2.scheduled_platform,
            now_utc=eval_dt,
            new_train_no=new_leg2.train_no,
            new_p_miss=round(1.0 - float(match["p_catch"]), 4),
        )
        self.store.put_alert_state(reset_state.to_dict())
        resolved_count = self.store.resolve_open_alerts(journey_id, fmt_utc(eval_dt))

        updated_journey = dict(journey)
        updated_journey["legs"] = [journey["legs"][0], new_leg2.to_dict()]
        updated_journey["autoplay"] = False
        result = self._persist_evaluation(
            updated_journey,
            eval_dt=eval_dt,
            tick=None,
            pf_dep_override=new_leg2.scheduled_platform,
        )
        return {
            "journey": result["journey"],
            "assessment": result["assessment"],
            "alternatives": result["alternatives"],
            "resolved_alerts_count": resolved_count,
        }

    def refresh_journey(self, journey_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        eval_dt = self._eval_clock(journey)
        if self._is_live(journey):
            self._poll_live(journey, eval_dt)
        elif not journey.get("scenario_id"):
            leg1 = _dict_to_leg(journey["legs"][0])
            tk1 = self._train_key(journey, leg1)
            obs = self.provider.fetch_observation(leg1.train_no, leg1.service_date, tk1, eval_dt)
            if obs is not None:
                self.store.put_observation(obs.to_dict())
        result = self._persist_evaluation(
            journey, eval_dt=eval_dt, pf_dep_override=self._pf_dep_override(journey)
        )
        return {
            "journey": result["journey"],
            "assessment": result["assessment"],
            "decision": result["decision"],
            "alert_created": result["alert_created"],
        }

    def load_replay(
        self,
        scenario_id: str,
        notify_email: str | None = None,
        autoplay: bool = False,
    ) -> dict[str, Any]:
        try:
            sc = self.catalog.get_scenario(scenario_id)
        except ValueError as exc:
            raise ServiceError("VALIDATION_ERROR", str(exc)) from exc

        email = validate_email(notify_email)
        svc_date = default_replay_service_date()
        leg1 = self.catalog.build_leg_snapshot(
            sc.leg1_train_no, sc.origin, sc.interchange_station, svc_date
        )
        leg2 = self.catalog.build_leg_snapshot(
            sc.leg2_train_no, sc.interchange_station, sc.destination, svc_date
        )
        wall = now_utc()
        jid = uuid.uuid4().hex[:10]
        journey: dict[str, Any] = {
            "journey_id": jid,
            "label": sc.title,
            "origin": sc.origin,
            "interchange_station": sc.interchange_station,
            "destination": sc.destination,
            "service_date": svc_date,
            "passenger_profile": sc.passenger_profile,
            "extra_cushion_min": sc.extra_cushion_min,
            "legs": [leg1.to_dict(), leg2.to_dict()],
            "status": "SAFE",
            "p_miss": 0.0,
            "data_quality": "LIVE_FRESH",
            "scenario_id": sc.scenario_id,
            "weather_mode": "preset",
            "replay_tick": 1,
            "autoplay": bool(autoplay),
            "notify_email": email,
            "created_at_utc": fmt_utc(wall),
            "updated_at_utc": fmt_utc(wall),
            "next_eval_at_utc": fmt_utc(add_minutes(wall, EVAL_INTERVAL_ACTIVE_MIN)),
        }
        tk1 = self._train_key(journey, leg1)
        eval_dt, obs = self.provider.build_tick_observation(
            sc.scenario_id, sc.ticks[0], leg1.sched_arr_utc, tk1
        )
        if obs is not None:
            self.store.put_observation(obs.to_dict())
        result = self._persist_evaluation(
            journey, eval_dt=eval_dt, tick=1, pf_dep_override=sc.ticks[0].pf_dep
        )
        return {
            "journey": result["journey"],
            "assessment": result["assessment"],
            "alternatives": result["alternatives"],
            "baseline_comparison": self.get_baseline_comparison(result["journey"]),
            "total_ticks": len(sc.ticks),
        }

    def step_replay(self, journey_id: str, count: int = 1) -> dict[str, Any]:
        steps = max(1, min(int(count), 10))
        last_result: dict[str, Any] | None = None
        for _ in range(steps):
            journey = self.get_journey_or_404(journey_id)
            sc_id = journey.get("scenario_id")
            if not sc_id:
                raise ServiceError(
                    "VALIDATION_ERROR", "Journey is not a replay scenario.", status_code=400
                )
            sc = self.catalog.get_scenario(str(sc_id))
            cur_tick = int(journey.get("replay_tick", 0))
            if cur_tick >= len(sc.ticks):
                assessment, alts, state = self._build_read_view(journey)
                return {
                    "journey": journey,
                    "assessment": assessment,
                    "alternatives": alts,
                    "decision": {
                        "action": "NO_CHANGE",
                        "send_sns": False,
                        "event_type": None,
                        "severity": "INFO",
                        "band": journey["status"],
                        "reason": "Scenario reached final tick.",
                        "pf_changed": False,
                    },
                    "alert_state": state,
                    "alert_created": None,
                    "baseline_comparison": self.get_baseline_comparison(journey),
                    "has_more_ticks": False,
                    "total_ticks": len(sc.ticks),
                }
            next_tick_no = cur_tick + 1
            scen_tick = sc.ticks[next_tick_no - 1]
            leg1 = _dict_to_leg(journey["legs"][0])
            tk1 = self._train_key(journey, leg1)
            eval_dt, obs = self.provider.build_tick_observation(
                str(sc_id), scen_tick, leg1.sched_arr_utc, tk1
            )
            if obs is not None:
                self.store.put_observation(obs.to_dict())
            updated = dict(journey)
            updated["replay_tick"] = next_tick_no
            pf_dep_ov = (
                scen_tick.pf_dep
                if str(journey["legs"][1]["train_no"]) == sc.leg2_train_no
                else None
            )
            last_result = self._persist_evaluation(
                updated,
                eval_dt=eval_dt,
                tick=next_tick_no,
                pf_dep_override=pf_dep_ov,
                expected_tick_for_lock=cur_tick,
            )

        assert last_result is not None
        sc = self.catalog.get_scenario(str(last_result["journey"]["scenario_id"]))
        return {
            **last_result,
            "baseline_comparison": self.get_baseline_comparison(last_result["journey"]),
            "has_more_ticks": int(last_result["journey"]["replay_tick"]) < len(sc.ticks),
            "total_ticks": len(sc.ticks),
        }

    def set_autoplay(self, journey_id: str, enabled: bool) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        updated = dict(journey)
        updated["autoplay"] = bool(enabled)
        updated["updated_at_utc"] = fmt_utc(now_utc())
        if enabled:
            updated["next_eval_at_utc"] = fmt_utc(now_utc())
        self.store.put_journey(updated)
        return {"journey": updated}

    def set_weather_mode(self, journey_id: str, mode: str) -> dict[str, Any]:
        cleaned = str(mode or "").strip().lower()
        if cleaned not in ("preset", "live"):
            raise ServiceError(
                "VALIDATION_ERROR", "weather mode must be 'preset' or 'live'."
            )
        journey = self.get_journey_or_404(journey_id)
        updated = dict(journey)
        updated["weather_mode"] = cleaned
        updated["updated_at_utc"] = fmt_utc(now_utc())
        assessment, alts, _ = self._build_read_view(updated)
        updated["status"] = assessment["status"]
        updated["p_miss"] = assessment["p_miss"]
        updated["data_quality"] = assessment["uncertainty"]["data_quality"]
        self.store.put_journey(updated)
        return {"journey": updated, "assessment": assessment, "alternatives": alts}

    def reset_replay(self, journey_id: str) -> dict[str, Any]:
        journey = self.get_journey_or_404(journey_id)
        sc_id = journey.get("scenario_id")
        if not sc_id:
            raise ServiceError("VALIDATION_ERROR", "Journey is not a replay scenario.")
        sc = self.catalog.get_scenario(str(sc_id))
        leg1 = _dict_to_leg(journey["legs"][0])
        leg2 = self.catalog.build_leg_snapshot(
            sc.leg2_train_no, sc.interchange_station, sc.destination, leg1.service_date
        )
        tk1 = self._train_key(journey, leg1)
        self.store.delete_observations(tk1)
        self.store.delete_alert_state(journey_id, 0)
        self.store.delete_alerts_for_journey(journey_id)

        restored = dict(journey)
        restored["legs"] = [leg1.to_dict(), leg2.to_dict()]
        restored["replay_tick"] = 1
        restored["autoplay"] = False
        eval_dt, obs = self.provider.build_tick_observation(
            sc.scenario_id, sc.ticks[0], leg1.sched_arr_utc, tk1
        )
        if obs is not None:
            self.store.put_observation(obs.to_dict())
        result = self._persist_evaluation(
            restored, eval_dt=eval_dt, tick=1, pf_dep_override=sc.ticks[0].pf_dep
        )
        return {
            "journey": result["journey"],
            "assessment": result["assessment"],
            "alternatives": result["alternatives"],
            "baseline_comparison": self.get_baseline_comparison(result["journey"]),
            "has_more_ticks": len(sc.ticks) > 1,
            "total_ticks": len(sc.ticks),
        }

    def list_alerts(
        self, journey_id: str | None = None, unread_only: bool = False
    ) -> dict[str, Any]:
        rows = self.store.list_alerts(journey_id=journey_id)
        unread = sum(1 for r in rows if r.get("acknowledged_at_utc") is None)
        if unread_only:
            rows = [r for r in rows if r.get("acknowledged_at_utc") is None]
        return {"alerts": rows, "unread_count": unread}

    def ack_alert(self, journey_id: str, sk_ts_id: str) -> dict[str, Any]:
        if not journey_id or not sk_ts_id:
            raise ServiceError("VALIDATION_ERROR", "journey_id and sk_ts_id are required.")
        alert = self.store.ack_alert(journey_id, sk_ts_id, fmt_utc(now_utc()))
        if alert is None:
            raise ServiceError("NOT_FOUND", "Alert not found.", status_code=404)
        return {"alert": alert}

    def subscribe_email(self, email_raw: str | None) -> dict[str, Any]:
        allow = os.environ.get("ALLOW_PUBLIC_SUBSCRIBE", "true").strip().lower()
        if allow in ("0", "false", "no"):
            raise ServiceError(
                "FORBIDDEN",
                "Public email subscriptions are disabled on this deployment.",
                status_code=403,
            )
        email = validate_email(email_raw)
        if email is None:
            raise ServiceError("VALIDATION_ERROR", "Email address is required.")
        max_subs = _max_public_subscriptions()
        email_hash = hashlib.sha256(email.lower().encode("utf-8")).hexdigest()
        registry = self.store.get_journey(SUBS_REGISTRY_ID) or {
            "journey_id": SUBS_REGISTRY_ID,
            "hashes": [],
        }
        hashes = [str(h) for h in registry.get("hashes", [])]
        is_new = email_hash not in hashes
        if is_new and len(hashes) >= max_subs:
            raise ServiceError(
                "RATE_LIMITED",
                f"Public email subscription cap ({max_subs}) reached on this demo deployment.",
                status_code=429,
            )
        resp = self.notifier.subscribe_email(email)
        if is_new:
            hashes.append(email_hash)
            self.store.put_journey(
                {
                    "journey_id": SUBS_REGISTRY_ID,
                    "hashes": hashes,
                    "updated_at_utc": fmt_utc(now_utc()),
                }
            )
        return resp
