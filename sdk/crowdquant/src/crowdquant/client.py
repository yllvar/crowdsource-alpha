from __future__ import annotations

import gzip
import hashlib
import logging
from typing import List, Union, Optional
from uuid import UUID

import orjson
import pandas as pd
import requests

from .models import Prediction, Submission

logger = logging.getLogger("crowdquant")

class CrowdQuantClient:
    """The main entry point for interacting with the CrowdQuant platform."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api.crowdquant.io",
        timeout: int = 30,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        if api_key:
            self.session.headers.update({"X-API-KEY": api_key})
        self.timeout = timeout

    def get_current_cycle(self) -> dict:
        """Fetch the current active submission cycle."""
        response = self.session.get(f"{self.base_url}/cycle/active", timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def submit(
        self,
        cycle_id: Union[str, UUID],
        user_id: Union[str, UUID],
        predictions: Union[List[Prediction], pd.DataFrame, List[dict]],
        idempotency_key: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> dict:
        """Submit predictions to the platform."""
        import uuid

        # 1. Normalize predictions to the expected format
        formatted_preds = self._normalize_predictions(predictions)
        
        # 2. Build the full payload matching SubmissionSchema
        payload = {
            "cycle_id": str(cycle_id),
            "user_id": str(user_id),
            "predictions": formatted_preds,
            "metadata": metadata or {}
        }
        
        # 3. Serialize and hash for integrity check
        raw_json_bytes = orjson.dumps(payload)
        payload_hash = hashlib.sha256(raw_json_bytes).hexdigest()
        
        # 4. Prepare headers
        headers = {
            "Content-Type": "application/json",
            "Idempotency-Key": idempotency_key or str(uuid.uuid4()),
            "X-Submission-Hash": payload_hash
        }
            
        logger.info(f"Submitting {len(formatted_preds)} predictions for cycle {cycle_id}...")
        
        # 5. Submit as raw JSON bytes to ensure hash matches perfectly
        response = self.session.post(
            f"{self.base_url}/submit",
            data=raw_json_bytes,
            headers=headers,
            timeout=self.timeout
        )
        
        if response.status_code != 202:
            try:
                error_detail = response.json().get("detail", response.text)
                logger.error(f"Submission failed: {error_detail}")
            except:
                logger.error(f"Submission failed with status {response.status_code}")
            response.raise_for_status()
            
        logger.info("Submission accepted successfully.")
        return response.json()

    def _normalize_predictions(
        self, 
        predictions: Union[List[Prediction], pd.DataFrame, List[dict]]
    ) -> List[dict]:
        """Convert various input formats into the list-of-dicts expected by the API."""
        if isinstance(predictions, pd.DataFrame):
            # Expecting columns: 'asset', 'probability'
            if not {'asset', 'probability'}.issubset(predictions.columns):
                raise ValueError("DataFrame must contain 'asset' and 'probability' columns")
            return predictions[['asset', 'probability']].to_dict(orient='records')
        
        if isinstance(predictions, list):
            if not predictions:
                raise ValueError("Predictions list cannot be empty")
            
            if isinstance(predictions[0], Prediction):
                return [p.model_dump() for p in predictions] # type: ignore
            
            if isinstance(predictions[0], dict):
                return predictions # type: ignore
                
        raise TypeError(f"Unsupported predictions format: {type(predictions)}")
