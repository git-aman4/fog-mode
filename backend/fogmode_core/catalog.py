"""Load and validate static corridor stations, trains, and replay scenarios."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from fogmode_core.constants import ALLOWED_EXTRA_CUSHIONS, MOBILITY_MULTIPLIERS
from fogmode_core.models import (
    LegSnapshot,
    Scenario,
    ScenarioTick,
    Station,
    Train,
    TrainStop,
)
from fogmode_core.time_utils import IST, expand_stop_utc, fmt_utc, parse_service_date

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "fogmode_data"


class Catalog:
    """In-memory validated catalog of stations, sample trains, and replay scenarios."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.stations: dict[str, Station] = {}
        self.station_list: tuple[Station, ...] = ()
        self.trains: dict[str, Train] = {}
        self.train_list: tuple[Train, ...] = ()
        self.scenarios: dict[str, Scenario] = {}
        self.scenario_list: tuple[Scenario, ...] = ()
        self.timetable_source: str = "curated-sample"
        self.timetable_disclaimer: str = ""
        self._load_and_validate()
        self._curated_station_codes = frozenset(self.stations)
        self._curated_train_nos = frozenset(self.trains)

    def _load_and_validate(self) -> None:
        stations_raw = json.loads((self.data_dir / "stations.json").read_text(encoding="utf-8"))
        stations: list[Station] = []
        station_map: dict[str, Station] = {}
        for row in stations_raw["stations"]:
            code = row["code"]
            if code in station_map:
                raise ValueError(f"Duplicate station code: {code}")
            islands = tuple(tuple(int(p) for p in grp) for grp in row["islands"])
            seen = [p for grp in islands for p in grp]
            expected = list(range(1, int(row["platforms"]) + 1))
            if sorted(seen) != expected:
                raise ValueError(
                    f"Station {code} islands {seen} do not cover platforms 1..{row['platforms']}"
                )
            st = Station(
                code=code,
                name=row["name"],
                platforms=int(row["platforms"]),
                islands=islands,
                has_elevator=bool(row["has_elevator"]),
                lat=float(row["lat"]),
                lon=float(row["lon"]),
            )
            stations.append(st)
            station_map[code] = st
        self.stations = station_map
        self.station_list = tuple(stations)

        trains_raw = json.loads((self.data_dir / "trains.json").read_text(encoding="utf-8"))
        self.timetable_source = str(trains_raw.get("source", "curated-sample"))
        self.timetable_disclaimer = str(trains_raw.get("disclaimer", ""))
        trains: list[Train] = []
        train_map: dict[str, Train] = {}
        for row in trains_raw["trains"]:
            train_no = row["train_no"]
            if train_no in train_map:
                raise ValueError(f"Duplicate train_no: {train_no}")
            stops: list[TrainStop] = []
            prev_time: int | None = None
            for s in row["stops"]:
                st_code = s["station"]
                if st_code not in self.stations:
                    raise ValueError(f"Train {train_no} references unknown station {st_code}")
                arr_m = int(s["arr_min"]) if s["arr_min"] is not None else None
                dep_m = int(s["dep_min"]) if s["dep_min"] is not None else None
                if arr_m is not None and dep_m is not None and arr_m > dep_m:
                    raise ValueError(f"Train {train_no} stop {st_code} has arr_min > dep_min")
                first_t = arr_m if arr_m is not None else dep_m
                if first_t is None:
                    raise ValueError(f"Train {train_no} stop {st_code} missing both arr/dep")
                if prev_time is not None and first_t <= prev_time:
                    raise ValueError(f"Train {train_no} stop times are not strictly increasing")
                prev_time = dep_m if dep_m is not None else arr_m
                pf = int(s["platform"]) if s.get("platform") is not None else None
                if pf is not None and not (1 <= pf <= self.stations[st_code].platforms):
                    raise ValueError(f"Train {train_no} stop {st_code} invalid platform {pf}")
                stops.append(TrainStop(station=st_code, arr_min=arr_m, dep_min=dep_m, platform=pf))
            if len(stops) < 2:
                raise ValueError(f"Train {train_no} must have at least 2 stops")
            tr = Train(
                train_no=train_no,
                train_name=row["train_name"],
                stops=tuple(stops),
                source=self.timetable_source,
            )
            trains.append(tr)
            train_map[train_no] = tr
        self.trains = train_map
        self.train_list = tuple(trains)

        scen_raw = json.loads((self.data_dir / "scenarios.json").read_text(encoding="utf-8"))
        scenarios: list[Scenario] = []
        scen_map: dict[str, Scenario] = {}
        for row in scen_raw["scenarios"]:
            sid = row["scenario_id"]
            if sid in scen_map:
                raise ValueError(f"Duplicate scenario_id: {sid}")
            for code_key in ("origin", "interchange_station", "destination"):
                if row[code_key] not in self.stations:
                    raise ValueError(f"Scenario {sid} references unknown {code_key}")
            if row["leg1_train_no"] not in self.trains or row["leg2_train_no"] not in self.trains:
                raise ValueError(f"Scenario {sid} references unknown train")
            if row["passenger_profile"] not in MOBILITY_MULTIPLIERS:
                raise ValueError(f"Scenario {sid} invalid profile {row['passenger_profile']}")
            if int(row["extra_cushion_min"]) not in ALLOWED_EXTRA_CUSHIONS:
                raise ValueError(f"Scenario {sid} invalid extra_cushion_min")
            ticks: list[ScenarioTick] = []
            prev_eval: int | None = None
            for idx, t in enumerate(row["ticks"], start=1):
                if int(t["tick"]) != idx:
                    raise ValueError(f"Scenario {sid} tick numbering must be 1..N")
                eval_m = int(t["eval_rel_min"])
                if prev_eval is not None and eval_m <= prev_eval:
                    raise ValueError(f"Scenario {sid} eval_rel_min must strictly increase")
                prev_eval = eval_m
                ticks.append(
                    ScenarioTick(
                        tick=idx,
                        eval_rel_min=eval_m,
                        emit_obs=bool(t["emit_obs"]),
                        delay_min=float(t["delay_min"]) if t.get("delay_min") is not None else None,
                        pf_arr=int(t["pf_arr"]) if t.get("pf_arr") is not None else None,
                        pf_dep=int(t["pf_dep"]) if t.get("pf_dep") is not None else None,
                        cancelled=bool(t.get("cancelled", False)),
                        note=str(t.get("note", "")),
                        leg2_delay_min=(
                            float(t["leg2_delay_min"])
                            if t.get("leg2_delay_min") is not None
                            else None
                        ),
                        leg2_cancelled=bool(t.get("leg2_cancelled", False)),
                    )
                )
            if not ticks:
                raise ValueError(f"Scenario {sid} must have at least 1 tick")
            sc = Scenario(
                scenario_id=sid,
                title=row["title"],
                description=row["description"],
                origin=row["origin"],
                interchange_station=row["interchange_station"],
                destination=row["destination"],
                leg1_train_no=row["leg1_train_no"],
                leg2_train_no=row["leg2_train_no"],
                passenger_profile=row["passenger_profile"],
                extra_cushion_min=int(row["extra_cushion_min"]),
                fog_visibility_m=float(row["fog_visibility_m"]),
                ticks=tuple(ticks),
            )
            scenarios.append(sc)
            scen_map[sid] = sc
        self.scenarios = scen_map
        self.scenario_list = tuple(scenarios)

    def register_station(self, station: Station) -> None:
        """Add a live-resolved station. Curated stations (with real topology) are never replaced."""
        if station.code in self._curated_station_codes:
            return
        existing = self.stations.get(station.code)
        if existing is not None and existing.name != existing.code and station.name == station.code:
            return  # don't downgrade a named station to a bare placeholder
        self.stations[station.code] = station
        self.station_list = tuple(self.stations.values())

    def register_train(self, train: Train) -> None:
        """Add a live-resolved train. Curated trains are never replaced; fuller schedules win."""
        if train.train_no in self._curated_train_nos:
            return
        existing = self.trains.get(train.train_no)
        if existing is not None and len(existing.stops) > len(train.stops):
            return
        self.trains[train.train_no] = train
        self.train_list = tuple(self.trains.values())

    def get_station(self, code: str) -> Station:
        st = self.stations.get(code.upper())
        if st is None:
            raise ValueError(f"Unknown station code: {code}")
        return st

    def get_train(self, train_no: str) -> Train:
        tr = self.trains.get(train_no.upper())
        if tr is None:
            raise ValueError(f"Unknown train number: {train_no}")
        return tr

    def get_scenario(self, scenario_id: str) -> Scenario:
        sc = self.scenarios.get(scenario_id)
        if sc is None:
            raise ValueError(f"Unknown scenario_id: {scenario_id}")
        return sc

    def build_leg_snapshot(
        self,
        train_no: str,
        from_station: str,
        to_station: str,
        service_date: str,
    ) -> LegSnapshot:
        parse_service_date(service_date)
        train = self.get_train(train_no)
        frm = self.get_station(from_station).code
        to = self.get_station(to_station).code
        start = train.find_stop(frm)
        end = train.find_stop(to)
        if start is None or end is None or start[0] >= end[0]:
            raise ValueError(f"Train {train_no} does not travel {frm} -> {to}")
        dep_stop = start[1]
        arr_stop = end[1]
        if dep_stop.dep_min is None or arr_stop.arr_min is None:
            raise ValueError(f"Train {train_no} lacks dep/arr time for {frm} -> {to}")
        dep_utc = expand_stop_utc(service_date, dep_stop.dep_min)
        arr_utc = expand_stop_utc(service_date, arr_stop.arr_min)
        return LegSnapshot(
            train_no=train.train_no,
            train_name=train.train_name,
            from_station=frm,
            to_station=to,
            service_date=service_date,
            sched_dep_utc=fmt_utc(dep_utc),
            sched_arr_utc=fmt_utc(arr_utc),
            scheduled_platform=dep_stop.platform if dep_stop.platform is not None else None,
        )

    def leg_arrival_platform(self, train_no: str, station_code: str) -> int | None:
        train = self.get_train(train_no)
        hit = train.find_stop(station_code.upper())
        return hit[1].platform if hit is not None else None

    def search_trains(self, from_station: str, to_station: str, service_date: str) -> list[dict]:
        parse_service_date(service_date)
        frm = self.get_station(from_station).code
        to = self.get_station(to_station).code
        results: list[dict] = []
        for train in self.train_list:
            start = train.find_stop(frm)
            end = train.find_stop(to)
            if start is None or end is None or start[0] >= end[0]:
                continue
            dep_min = start[1].dep_min
            arr_min = end[1].arr_min
            if dep_min is None or arr_min is None:
                continue
            dep_utc = expand_stop_utc(service_date, dep_min)
            arr_utc = expand_stop_utc(service_date, arr_min)
            results.append(
                {
                    "train_no": train.train_no,
                    "train_name": train.train_name,
                    "from_station": frm,
                    "to_station": to,
                    "service_date": service_date,
                    "sched_dep_utc": fmt_utc(dep_utc),
                    "sched_arr_utc": fmt_utc(arr_utc),
                    "platform": start[1].platform,
                    "arrival_platform": end[1].platform,
                    "duration_min": arr_min - dep_min,
                    "source": self.timetable_source,
                }
            )
        results.sort(key=lambda r: r["sched_dep_utc"])
        return results

    def find_onward_candidates(
        self,
        from_station: str,
        to_station: str,
        ref_arr_utc: datetime,
        exclude_train_no: str | None = None,
        window_after_hours: float = 12.0,
    ) -> list[LegSnapshot]:
        """Search onward services across [D-1, D, D+1] IST to handle midnight crossings."""
        frm = self.get_station(from_station).code
        to = self.get_station(to_station).code
        base_date = ref_arr_utc.astimezone(IST).date()
        earliest = ref_arr_utc - timedelta(hours=1)
        latest = ref_arr_utc + timedelta(hours=window_after_hours)
        seen: set[tuple[str, str]] = set()
        candidates: list[LegSnapshot] = []
        for delta in (-1, 0, 1):
            svc_str = (base_date + timedelta(days=delta)).isoformat()
            for train in self.train_list:
                if exclude_train_no and train.train_no == exclude_train_no:
                    continue
                if train.run_days and _WEEKDAYS[
                    date.fromisoformat(svc_str).weekday()
                ] not in train.run_days:
                    continue
                start = train.find_stop(frm)
                end = train.find_stop(to)
                if start is None or end is None or start[0] >= end[0]:
                    continue
                dep_min = start[1].dep_min
                arr_min = end[1].arr_min
                if dep_min is None or arr_min is None:
                    continue
                dep_utc = expand_stop_utc(svc_str, dep_min)
                if not (earliest <= dep_utc <= latest):
                    continue
                key = (train.train_no, svc_str)
                if key in seen:
                    continue
                seen.add(key)
                arr_utc = expand_stop_utc(svc_str, arr_min)
                candidates.append(
                    LegSnapshot(
                        train_no=train.train_no,
                        train_name=train.train_name,
                        from_station=frm,
                        to_station=to,
                        service_date=svc_str,
                        sched_dep_utc=fmt_utc(dep_utc),
                        sched_arr_utc=fmt_utc(arr_utc),
                        scheduled_platform=start[1].platform,
                    )
                )
        candidates.sort(key=lambda c: c.sched_dep_utc)
        return candidates


_DEFAULT_CATALOG: Catalog | None = None


def get_default_catalog() -> Catalog:
    global _DEFAULT_CATALOG
    if _DEFAULT_CATALOG is None:
        _DEFAULT_CATALOG = Catalog()
    return _DEFAULT_CATALOG
