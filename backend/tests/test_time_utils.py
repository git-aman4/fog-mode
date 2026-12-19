"""Tests for UTC/IST conversion, overnight expansion, and catalog integrity."""

from __future__ import annotations

import pytest
from fogmode_core.catalog import Catalog
from fogmode_core.time_utils import (
    expand_stop_utc,
    fmt_ist,
    fmt_utc,
    fmt_utc_compact,
    parse_service_date,
    parse_utc,
)


def test_overnight_offset_expansion():
    # 1710 minutes past 2026-12-19 00:00 IST == 2026-12-20 04:30 IST == 2026-12-19 23:00 UTC
    dt = expand_stop_utc("2026-12-19", 1710)
    assert fmt_utc(dt) == "2026-12-19T23:00:00Z"
    assert fmt_ist(dt) == "04:30 IST"
    assert fmt_ist(dt, include_date=True) == "20 Dec 04:30 IST"
    assert fmt_utc_compact(dt) == "20261219T230000Z"


def test_parse_utc_round_trip_and_invalid():
    dt = parse_utc("2026-12-19T23:00:00Z")
    assert fmt_utc(dt) == "2026-12-19T23:00:00Z"
    with pytest.raises(ValueError):
        parse_utc("")
    with pytest.raises(ValueError):
        parse_service_date("19-12-2026")


def test_catalog_validates_all_seed_entities(catalog: Catalog):
    assert len(catalog.station_list) == 15
    assert len(catalog.train_list) == 25
    assert len(catalog.scenario_list) == 5
    assert catalog.get_station("TDL").has_elevator is False
    assert catalog.get_station("CNB").platforms == 10
    assert catalog.get_station("DDR").platforms == 15
    assert catalog.timetable_source == "curated-sample"
    assert catalog.leg_arrival_platform("12556S", "CNB") == 6
    res = catalog.search_trains("NDLS", "CNB", "2026-12-19")
    assert any(r["train_no"] == "12420S" for r in res)
    wr = catalog.search_trains("BVI", "DDR", "2026-12-19")
    assert any(r["train_no"] == "WR90412S" for r in wr)
