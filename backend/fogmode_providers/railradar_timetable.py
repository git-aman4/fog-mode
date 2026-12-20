"""Resolve real Indian Railways trains/stations (via RailRadar) into Fog Mode catalog objects.

What is real vs assumed
- REAL: train numbers/names, stop sequence, scheduled arr/dep times, run days, platforms where
  RailRadar publishes them, station names and coordinates.
- ASSUMED: station platform-island topology and elevator availability are NOT provided by the
  API. Stations missing from the curated catalog get `islands=()` (unknown topology), which makes
  the transfer model fall back to its wide "UNKNOWN" distribution (mean 10 min, sigma 5.5 min)
  unless both trains use the same platform. That is deliberate: uncertainty, not false precision.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from fogmode_core.catalog import Catalog
from fogmode_core.models import LegSnapshot, Station, Train, TrainStop
from fogmode_core.time_utils import (
    IST,
    expand_stop_utc,
    fmt_utc,
    parse_service_date,
    parse_utc,
)

from fogmode_providers.railradar_client import RailRadarClient, RailRadarError

TIMETABLE_SOURCE_LIVE = "railradar"
_HHMM = re.compile(r"^\s*(\d{1,2}):(\d{2})")
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_ALT_CANDIDATES = 8


def _to_min(hhmm: Any, day: Any) -> int | None:
    if not hhmm:
        return None
    m = _HHMM.match(str(hhmm))
    if not m:
        return None
    try:
        d = int(day) if day is not None else 1
    except (TypeError, ValueError):
        d = 1
    return (max(d, 1) - 1) * 1440 + int(m.group(1)) * 60 + int(m.group(2))


def _pf(raw: Any) -> int | None:
    m = re.match(r"\s*(\d{1,2})", str(raw)) if raw is not None else None
    return int(m.group(1)) if m else None


def parse_schedule(payload: dict[str, Any]) -> tuple[Train, list[Station]]:
    """RailRadar `GET /v1/trains/{n}` payload -> (Train, stations seen in its route)."""
    meta = payload.get("train") or {}
    number = str(meta.get("number", "")).upper().strip()
    if not number:
        raise ValueError("Schedule payload has no train number")
    run_days = tuple(d for d in (meta.get("runDays") or ()) if d in _WEEKDAYS) or None
    stops: list[TrainStop] = []
    stations: dict[str, Station] = {}
    last_t = -1
    for row in payload.get("route") or []:
        st = row.get("station") or {}
        code = str(st.get("code", "")).upper().strip()
        if not code:
            continue
        arr = _to_min(row.get("arrival"), row.get("arrivalDay"))
        dep = _to_min(row.get("departure"), row.get("departureDay"))
        if arr is None and dep is None:
            continue
        first = arr if arr is not None else dep
        if first is not None and first < last_t:  # keep strictly forward-moving timetable
            continue
        last_t = dep if dep is not None else (arr if arr is not None else last_t)
        pf = _pf(row.get("platform"))
        stops.append(TrainStop(station=code, arr_min=arr, dep_min=dep, platform=pf))
        stations[code] = _station_from(st, pf, stations.get(code))
    if len(stops) < 2:
        raise ValueError(f"Train {number} schedule has fewer than 2 usable stops")
    train = Train(
        train_no=number,
        train_name=str(meta.get("name", number)),
        stops=tuple(stops),
        source=TIMETABLE_SOURCE_LIVE,
        run_days=run_days,
    )
    return train, list(stations.values())


def _station_from(raw: dict[str, Any], pf: int | None, prev: Station | None) -> Station:
    seen = max([x for x in (pf, prev.platforms if prev else None) if x] or [2])
    try:
        lat, lon = float(raw.get("lat")), float(raw.get("lng"))
    except (TypeError, ValueError):
        lat, lon = 0.0, 0.0
    return Station(
        code=str(raw.get("code", "")).upper(),
        name=str(raw.get("name") or raw.get("code") or ""),
        platforms=max(seen, 2),
        islands=(),  # unknown topology: see module docstring
        has_elevator=False,  # conservative: unknown -> assume none
        lat=lat,
        lon=lon,
    )


# -- (de)serialisation so Lambdas can rehydrate the catalog without re-calling the API -------------
def train_to_blob(train: Train) -> dict[str, Any]:
    return {
        "train_no": train.train_no,
        "train_name": train.train_name,
        "source": train.source,
        "run_days": list(train.run_days) if train.run_days else None,
        "stops": [[s.station, s.arr_min, s.dep_min, s.platform] for s in train.stops],
    }


def train_from_blob(raw: dict[str, Any]) -> Train:
    return Train(
        train_no=str(raw["train_no"]),
        train_name=str(raw["train_name"]),
        stops=tuple(TrainStop(s[0], s[1], s[2], s[3]) for s in raw["stops"]),
        source=str(raw.get("source", TIMETABLE_SOURCE_LIVE)),
        run_days=tuple(raw["run_days"]) if raw.get("run_days") else None,
    )


def station_from_blob(raw: dict[str, Any]) -> Station:
    return Station(
        code=raw["code"],
        name=raw["name"],
        platforms=int(raw["platforms"]),
        islands=tuple(tuple(int(p) for p in g) for g in raw["islands"]),
        has_elevator=bool(raw["has_elevator"]),
        lat=float(raw["lat"]),
        lon=float(raw["lon"]),
    )


def hydrate_catalog(catalog: Catalog, blob: dict[str, Any] | None) -> None:
    """Idempotently load a journey's persisted live timetable slice into the catalog."""
    if not blob:
        return
    for s in blob.get("stations", []):
        catalog.register_station(station_from_blob(s))
    for t in blob.get("trains", []):
        catalog.register_train(train_from_blob(t))


def _source_date_for_board(train: Train, from_code: str, board_date: date) -> str | None:
    """Source-departure date such that the train is at `from_code` on IST date `board_date`."""
    hit = train.find_stop(from_code)
    if hit is None:
        return None
    stop = hit[1]
    off = stop.dep_min if stop.dep_min is not None else stop.arr_min
    if off is None:
        return None
    for back in range(0, 4):
        src = board_date - timedelta(days=back)
        if expand_stop_utc(src.isoformat(), off).astimezone(IST).date() == board_date:
            return src.isoformat()
    return None


def _runs_on(train: Train, source_date: str) -> bool:
    if not train.run_days:
        return True
    return _WEEKDAYS[date.fromisoformat(source_date).weekday()] in train.run_days


def _leg(train: Train, frm: str, to: str, source_date: str) -> LegSnapshot:
    a, b = train.find_stop(frm), train.find_stop(to)
    if a is None or b is None or a[0] >= b[0]:
        raise ValueError(f"Train {train.train_no} does not travel {frm} -> {to}")
    dep, arr = a[1].dep_min, b[1].arr_min
    if dep is None or arr is None:
        raise ValueError(f"Train {train.train_no} lacks dep/arr time for {frm} -> {to}")
    return LegSnapshot(
        train_no=train.train_no,
        train_name=train.train_name,
        from_station=frm,
        to_station=to,
        service_date=source_date,
        sched_dep_utc=fmt_utc(expand_stop_utc(source_date, dep)),
        sched_arr_utc=fmt_utc(expand_stop_utc(source_date, arr)),
        scheduled_platform=a[1].platform,
    )


class LiveTimetable:
    """Builds journeys/alternatives from RailRadar and registers them into a Catalog."""

    def __init__(self, client: RailRadarClient, catalog: Catalog) -> None:
        self.client = client
        self.catalog = catalog

    def _load_train(self, train_no: str) -> Train:
        train, stations = parse_schedule(self.client.schedule(train_no))
        for st in stations:
            self.catalog.register_station(st)  # never overrides curated topology
        self.catalog.register_train(train)
        return self.catalog.get_train(train.train_no)

    def build_legs(
        self,
        origin: str,
        hub: str,
        dest: str,
        leg1_no: str,
        leg2_no: str,
        board_date: str,
    ) -> tuple[LegSnapshot, LegSnapshot, dict[str, Any]]:
        bd = parse_service_date(board_date)
        t1, t2 = self._load_train(leg1_no), self._load_train(leg2_no)
        src1 = _source_date_for_board(t1, origin, bd)
        if src1 is None:
            raise ValueError(f"Train {leg1_no} does not call at {origin} on {board_date}")
        if not _runs_on(t1, src1):
            raise ValueError(f"Train {leg1_no} does not run on its {src1} departure")
        leg1 = _leg(t1, origin, hub, src1)
        arr1 = parse_utc(leg1.sched_arr_utc)
        # Leg 2: first departure from the hub after Leg 1 arrives, across plausible source dates.
        best: LegSnapshot | None = None
        for back in range(-1, 4):
            src2 = (bd - timedelta(days=back)).isoformat()
            if not _runs_on(t2, src2):
                continue
            try:
                cand = _leg(t2, hub, dest, src2)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
            if parse_utc(cand.sched_dep_utc) > arr1 and (
                best is None or cand.sched_dep_utc < best.sched_dep_utc
            ):
                best = cand
        if best is None:
            raise ValueError(
                f"No departure of {leg2_no} from {hub} after Leg 1 arrives ({leg1.sched_arr_utc})."
            )
        stubs: list[Train] = []
        try:  # alternatives are best-effort; never block journey creation on them
            stubs = self.add_alternative_stubs(hub, dest, arr1)
        except RailRadarError:
            pass
        blob = self.export_blob([t1.train_no, t2.train_no], [origin, hub, dest], stubs)
        return leg1, best, blob

    def add_alternative_stubs(self, hub: str, dest: str, ref_arr: Any) -> list[Train]:
        """Two-stop stubs (hub dep -> dest arr) for onward alternatives, via trains-between."""
        base = ref_arr.astimezone(IST).date()
        out: dict[str, Train] = {}
        for delta in (-1, 0, 1):
            d = (base + timedelta(days=delta)).isoformat()
            data = self.client.trains_between(hub, dest, d)
            for row in (data or {}).get("trains", []):
                try:
                    tr = _stub_from_between(row, hub, dest)
                except (KeyError, ValueError, TypeError):
                    continue
                out.setdefault(tr.train_no, tr)
        cap = MAX_ALT_CANDIDATES * 3
        stubs = sorted(out.values(), key=lambda t: t.stops[0].dep_min or 0)[:cap]
        for tr in stubs:
            self.catalog.register_train(tr)
            for code in (hub, dest):
                if code not in self.catalog.stations:
                    self.catalog.register_station(
                        Station(code, code, 2, (), False, 0.0, 0.0)
                    )
        return stubs

    def export_blob(
        self,
        train_nos: list[str],
        station_codes: list[str],
        extra_trains: list[Train] | None = None,
    ) -> dict[str, Any]:
        trains = [self.catalog.get_train(n) for n in train_nos]
        trains += extra_trains or []
        stations = [self.catalog.get_station(c) for c in station_codes]
        return {
            "source": TIMETABLE_SOURCE_LIVE,
            "stations": [s.to_dict() for s in stations],
            "trains": [train_to_blob(t) for t in trains],
        }


def _stub_from_between(row: dict[str, Any], hub: str, dest: str) -> Train:
    t = row["train"]
    f, to = row["from"], row["to"]
    dep = _to_min(f.get("departure"), f.get("day"))
    arr = _to_min(to.get("arrival"), to.get("day"))
    if dep is None or arr is None:
        raise ValueError("missing times")
    if arr <= dep:  # arrival day is not reported separately; roll forward over midnight
        arr += 1440 * ((dep - arr) // 1440 + 1)
    run_days = tuple(d for d in (t.get("runDays") or ()) if d in _WEEKDAYS) or None
    return Train(
        train_no=str(t["number"]).upper(),
        train_name=str(t.get("name", t["number"])),
        stops=(
            TrainStop(hub, None, dep, None),
            TrainStop(dest, arr, None, None),
        ),
        source=TIMETABLE_SOURCE_LIVE,
        run_days=run_days,
    )
