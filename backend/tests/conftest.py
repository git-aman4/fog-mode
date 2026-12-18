"""Shared pytest fixtures for fogmode_core tests."""

from __future__ import annotations

import pytest
from fogmode_core.catalog import Catalog
from fogmode_core.time_utils import parse_utc
from fogmode_core.weather import weather_from_preset


@pytest.fixture
def catalog() -> Catalog:
    return Catalog()


@pytest.fixture
def cnb(catalog: Catalog):
    return catalog.get_station("CNB")


@pytest.fixture
def tdl(catalog: Catalog):
    return catalog.get_station("TDL")


@pytest.fixture
def dense_fog():
    return weather_from_preset("CNB", 180.0, parse_utc("2026-12-19T22:30:00Z"))


@pytest.fixture
def clear_weather():
    return weather_from_preset("CNB", 10000.0, parse_utc("2026-12-19T22:30:00Z"))


@pytest.fixture
def hero_legs(catalog: Catalog):
    leg1 = catalog.build_leg_snapshot("12420S", "NDLS", "CNB", "2026-12-19")
    leg2 = catalog.build_leg_snapshot("12560S", "CNB", "BSB", "2026-12-19")
    return leg1, leg2
