"""Frozen dataclasses defining Fog Mode's canonical domain schemas."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Station:
    code: str
    name: str
    platforms: int
    islands: tuple[tuple[int, ...], ...]
    has_elevator: bool
    lat: float
    lon: float

    def island_of(self, platform: int | None) -> int | None:
        if platform is None:
            return None
        for idx, group in enumerate(self.islands):
            if platform in group:
                return idx
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "platforms": self.platforms,
            "islands": [list(g) for g in self.islands],
            "has_elevator": self.has_elevator,
            "lat": self.lat,
            "lon": self.lon,
        }


@dataclass(frozen=True)
class TrainStop:
    station: str
    arr_min: int | None
    dep_min: int | None
    platform: int | None


@dataclass(frozen=True)
class Train:
    train_no: str
    train_name: str
    stops: tuple[TrainStop, ...]
    source: str = "curated-sample"
    run_days: tuple[str, ...] | None = None  # e.g. ("mon", "tue"); None = unknown/daily

    def find_stop(self, station_code: str) -> tuple[int, TrainStop] | None:
        for idx, stop in enumerate(self.stops):
            if stop.station == station_code:
                return idx, stop
        return None


@dataclass(frozen=True)
class ScenarioTick:
    tick: int
    eval_rel_min: int
    emit_obs: bool
    delay_min: float | None
    pf_arr: int | None
    pf_dep: int | None
    cancelled: bool
    note: str
    leg2_delay_min: float | None = None
    leg2_cancelled: bool = False


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    title: str
    description: str
    origin: str
    interchange_station: str
    destination: str
    leg1_train_no: str
    leg2_train_no: str
    passenger_profile: str
    extra_cushion_min: int
    fog_visibility_m: float
    ticks: tuple[ScenarioTick, ...]

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "description": self.description,
            "origin": self.origin,
            "interchange_station": self.interchange_station,
            "destination": self.destination,
            "leg1_train_no": self.leg1_train_no,
            "leg2_train_no": self.leg2_train_no,
            "passenger_profile": self.passenger_profile,
            "extra_cushion_min": self.extra_cushion_min,
            "fog_visibility_m": self.fog_visibility_m,
            "total_ticks": len(self.ticks),
        }


@dataclass(frozen=True)
class LegSnapshot:
    train_no: str
    train_name: str
    from_station: str
    to_station: str
    service_date: str
    sched_dep_utc: str
    sched_arr_utc: str
    scheduled_platform: int | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Observation:
    train_key: str
    observed_at_utc: str
    delay_min: float
    platform: int | None
    cancelled: bool
    provider: str
    is_simulated: bool
    fog_visibility_m: float | None = None
    fog_source: str = "default-clear"
    suspect_spike: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class WeatherReading:
    station_code: str
    visibility_m: float | None
    weather_code: int | None
    fog_factor: float
    fog_label: str  # "CLEAR" | "MIST" | "FOG" | "DENSE_FOG"
    fob_addon_min: float
    source: str
    observed_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class UncertaintyResult:
    mu_delay_min: float
    mu_arr_utc: str
    sigma_arr_min: float
    age_min: float | None
    drift_slope_per_min: float
    drift_proj_min: float
    data_quality: str  # LIVE_FRESH | AGING | PATCHY_GAP | DARK | SUSPECT_SPIKE | NO_DATA
    suspect_spike: bool
    last_valid_obs_utc: str | None
    last_raw_obs_utc: str | None
    last_valid_platform: int | None
    any_cancelled: bool
    fog_factor: float
    fog_label: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TransferResult:
    pf_arr: int | None
    pf_dep: int | None
    relation: str  # SAME_PLATFORM | SAME_ISLAND | CROSS_FOB | FAR_CROSS_FOB | UNKNOWN
    island_gap: int | None
    base_min: float
    mobility_mult: float
    fob_addon_min: float
    elevator_penalty_min: float
    extra_cushion_min: int
    mu_xfer_min: float
    sigma_xfer_min: float
    p50_min: float
    p90_min: float
    explanation: str
    sensitivity: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RiskAssessment:
    status: str  # SAFE | WATCH | HIGH_RISK | CRITICAL | MISSED | UNKNOWN
    p_miss: float
    buffer_p10_min: float | None
    buffer_p50_min: float | None
    buffer_p90_min: float | None
    leg2_delay_raw_min: float | None
    leg2_delay_credited_min: float
    leg2_delay_note: str | None
    decision_countdown_min: float | None
    explanation: str
    uncertainty: UncertaintyResult
    transfer: TransferResult
    weather: WeatherReading
    evaluated_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "p_miss": self.p_miss,
            "buffer_p10_min": self.buffer_p10_min,
            "buffer_p50_min": self.buffer_p50_min,
            "buffer_p90_min": self.buffer_p90_min,
            "leg2_delay_raw_min": self.leg2_delay_raw_min,
            "leg2_delay_credited_min": self.leg2_delay_credited_min,
            "leg2_delay_note": self.leg2_delay_note,
            "decision_countdown_min": self.decision_countdown_min,
            "explanation": self.explanation,
            "uncertainty": self.uncertainty.to_dict(),
            "transfer": self.transfer.to_dict(),
            "weather": self.weather.to_dict(),
            "evaluated_at_utc": self.evaluated_at_utc,
        }


@dataclass(frozen=True)
class AlertDecision:
    action: str
    send_sns: bool
    event_type: str | None
    severity: str  # INFO | WARN | HIGH | CRITICAL | RECOVERY
    band: str
    reason: str
    pf_changed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AlertState:
    journey_id: str
    connection_index: int = 0
    last_band: str = "SAFE"
    pending_lower_count: int = 0
    last_alert_sent_at_utc: str | None = None
    last_alert_band: str | None = None
    last_pf_arr: int | None = None
    last_pf_dep: int | None = None
    blind_spot_sent: bool = False
    ever_alerted: bool = False
    decision_log: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "journey_id": self.journey_id,
            "connection_index": self.connection_index,
            "last_band": self.last_band,
            "pending_lower_count": self.pending_lower_count,
            "last_alert_sent_at_utc": self.last_alert_sent_at_utc,
            "last_alert_band": self.last_alert_band,
            "last_pf_arr": self.last_pf_arr,
            "last_pf_dep": self.last_pf_dep,
            "blind_spot_sent": self.blind_spot_sent,
            "ever_alerted": self.ever_alerted,
            "decision_log": list(self.decision_log),
        }


@dataclass(frozen=True)
class AlternativeOption:
    option_id: str
    train_no: str
    train_name: str
    from_station: str
    to_station: str
    service_date: str
    dep_utc: str
    arr_utc: str
    platform: int | None
    p_catch: float
    buffer_p50_min: float
    buffer_p10_min: float
    delay_min: float
    extra_travel_min: float
    tag: str | None  # BEST_OPTION | SAFEST | FASTEST | None
    tight: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BaselineComparison:
    naive_alerts_sent: int
    fogmode_alerts_sent: int
    fogmode_risk_alerts_sent: int
    false_alarms_suppressed: int
    blind_spots_caught: int
    platform_shifts_caught: int
    lead_time_before_backup_min: float | None
    ticks: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "naive_alerts_sent": self.naive_alerts_sent,
            "fogmode_alerts_sent": self.fogmode_alerts_sent,
            "fogmode_risk_alerts_sent": self.fogmode_risk_alerts_sent,
            "false_alarms_suppressed": self.false_alarms_suppressed,
            "blind_spots_caught": self.blind_spots_caught,
            "platform_shifts_caught": self.platform_shifts_caught,
            "lead_time_before_backup_min": self.lead_time_before_backup_min,
            "ticks": list(self.ticks),
        }


def make_replay_train_key(train_no: str, service_date: str, journey_id: str) -> str:
    """Scope simulated replay observations per journey to avoid cross-demo collisions."""
    return f"{train_no}#{service_date}#{journey_id}"


def make_live_train_key(train_no: str, service_date: str) -> str:
    """Shared train observation key for real external live feeds."""
    return f"{train_no}#{service_date}"
