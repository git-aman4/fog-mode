"""Optional external Indian Railways API adapter stub (env-configured, not active by default)."""

from __future__ import annotations

import os
from datetime import datetime

from fogmode_core.constants import PROVIDER_EXTERNAL
from fogmode_core.models import Observation


class ExternalRailProviderStub:
    """Drop-in interface for a licensed live rail API key stored in SSM/Lambda env."""

    name = PROVIDER_EXTERNAL
    is_simulated = False

    def __init__(self, api_key: str | None = None, base_url: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("EXTERNAL_RAIL_API_KEY", "")
        self.base_url = base_url or os.environ.get("EXTERNAL_RAIL_API_BASE_URL", "")

    def fetch_observation(
        self,
        train_no: str,
        service_date: str,
        train_key: str,
        now_utc: datetime,
    ) -> Observation | None:
        if not self.api_key or not self.base_url:
            raise RuntimeError(
                "ExternalRailProviderStub requires EXTERNAL_RAIL_API_KEY and "
                "EXTERNAL_RAIL_API_BASE_URL environment variables."
            )
        raise NotImplementedError(
            "Configure provider-specific response mapping once licensed API credentials are set."
        )
