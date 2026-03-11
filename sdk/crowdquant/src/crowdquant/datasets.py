from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

import pandas as pd
import requests

logger = logging.getLogger("crowdquant.datasets")

class DatasetLoader:
    """Helper for fetching feature and historical data for ML modeling."""

    def __init__(self, base_url: str = "https://api.crowdquant.io/datasets", api_key: Optional[str] = None):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        if api_key:
            self.session.headers.update({"X-API-KEY": api_key})

    def get_features(self, cycle_id: str) -> pd.DataFrame:
        """Download feature set for a specific cycle."""
        logger.info(f"Downloading features for cycle {cycle_id}...")
        url = f"{self.base_url}/{cycle_id}/features"
        response = self.session.get(url, timeout=60)
        response.raise_for_status()
        
        # Example assumes the backend returns Parquet or CSV
        # Using CSV as fallback for this example
        from io import BytesIO
        return pd.read_csv(BytesIO(response.content))

    def get_historical_scores(self, user_id: str) -> pd.DataFrame:
        """Download historical performance data for modeling calibration."""
        logger.info(f"Downloading history for user {user_id}...")
        url = f"{self.base_url}/history/{user_id}"
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return pd.DataFrame(response.json())
