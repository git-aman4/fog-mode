"""UTC storage & IST display helpers (pure stdlib, portable across Windows/Linux)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    IST = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:  # pragma: no cover - fallback if host lacks tzdata
    IST = timezone(timedelta(hours=5, minutes=30))  # type: ignore[assignment]


def now_utc() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def parse_utc(iso_str: str) -> datetime:
    if not isinstance(iso_str, str) or not iso_str.strip():
        raise ValueError("Timestamp must be a non-empty ISO-8601 string")
    raw = iso_str.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def fmt_utc(dt: datetime) -> str:
    aware = dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    return aware.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_utc_compact(dt: datetime) -> str:
    """URL-safe compact UTC timestamp for DynamoDB sort keys."""
    aware = dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    return aware.replace(microsecond=0).strftime("%Y%m%dT%H%M%SZ")


def fmt_ist(dt: datetime, include_date: bool = False) -> str:
    local = dt.astimezone(IST)
    if include_date:
        return local.strftime("%d %b %H:%M IST")
    return local.strftime("%H:%M IST")


def parse_service_date(service_date: str) -> date:
    try:
        parsed = date.fromisoformat(service_date)
    except ValueError as exc:
        raise ValueError(f"Invalid service_date '{service_date}'; expected YYYY-MM-DD") from exc
    if parsed.isoformat() != service_date:
        raise ValueError(f"Invalid service_date '{service_date}'; expected YYYY-MM-DD")
    return parsed


def expand_stop_utc(service_date: str, offset_min: int) -> datetime:
    """Expand an integer minute offset relative to service_date 00:00 IST into UTC."""
    svc = parse_service_date(service_date)
    midnight_ist = datetime(svc.year, svc.month, svc.day, 0, 0, tzinfo=IST)
    return (midnight_ist + timedelta(minutes=offset_min)).astimezone(UTC)


def add_minutes(dt: datetime, minutes: float) -> datetime:
    return dt + timedelta(minutes=minutes)


def minutes_between(later: datetime, earlier: datetime) -> float:
    return (later - earlier).total_seconds() / 60.0


def current_ist_date_str(ref_utc: datetime | None = None) -> str:
    base = ref_utc if ref_utc is not None else now_utc()
    return base.astimezone(IST).date().isoformat()


def default_replay_service_date(ref_utc: datetime | None = None) -> str:
    """Pick service_date so overnight Day+1 04:30 IST arrival aligns cleanly."""
    base = ref_utc if ref_utc is not None else now_utc()
    local = base.astimezone(IST)
    if local.hour < 12:
        return (local.date() - timedelta(days=1)).isoformat()
    return local.date().isoformat()
