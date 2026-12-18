"""Protocol for pluggable live or simulated rail observation providers."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from fogmode_core.models import Observation


class LiveDataProvider(Protocol):
    name: str
    is_simulated: bool

    def fetch_observation(
        self,
        train_no: str,
        service_date: str,
        train_key: str,
        now_utc: datetime,
    ) -> Observation | None: ...
