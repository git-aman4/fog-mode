"""Deterministic scenario-driven replay provider clearly labelled as simulated."""

from __future__ import annotations

from datetime import datetime

from fogmode_core.catalog import Catalog
from fogmode_core.constants import PROVIDER_REPLAY, WEATHER_SOURCE_SCENARIO
from fogmode_core.models import Observation, ScenarioTick
from fogmode_core.time_utils import add_minutes, fmt_utc, parse_utc


class ReplayFogProvider:
    name = PROVIDER_REPLAY
    is_simulated = True

    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog

    def build_tick_observation(
        self,
        scenario_id: str,
        tick: ScenarioTick,
        leg1_sched_arr_utc: str,
        train_key: str,
    ) -> tuple[datetime, Observation | None]:
        """Return (eval_dt_utc, observation_or_none) for a scenario tick."""
        sc = self.catalog.get_scenario(scenario_id)
        eval_dt = add_minutes(parse_utc(leg1_sched_arr_utc), tick.eval_rel_min)
        if not tick.emit_obs or tick.delay_min is None:
            return eval_dt, None
        obs = Observation(
            train_key=train_key,
            observed_at_utc=fmt_utc(eval_dt),
            delay_min=float(tick.delay_min),
            platform=tick.pf_arr,
            cancelled=tick.cancelled,
            provider=self.name,
            is_simulated=True,
            fog_visibility_m=sc.fog_visibility_m,
            fog_source=WEATHER_SOURCE_SCENARIO,
        )
        return eval_dt, obs

    def fetch_observation(
        self,
        train_no: str,
        service_date: str,
        train_key: str,
        now_utc: datetime,
    ) -> Observation | None:
        """Default on-time sample observation for custom non-replay journeys."""
        return Observation(
            train_key=train_key,
            observed_at_utc=fmt_utc(now_utc),
            delay_min=5.0,
            platform=None,
            cancelled=False,
            provider=self.name,
            is_simulated=True,
            fog_visibility_m=None,
            fog_source="default-clear",
        )
