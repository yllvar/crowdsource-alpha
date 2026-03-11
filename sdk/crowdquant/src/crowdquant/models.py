from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class Prediction(BaseModel):
    """A single asset prediction."""
    asset: str = Field(..., description="The ticker or asset ID (e.g., BTC/USD)")
    probability: float = Field(..., ge=0.0, le=1.0, description="Predicted probability of an upward move")

    @field_validator("probability")
    @classmethod
    def validate_prob(cls, v: float) -> float:
        # Platform allows 0 and 1 but we clip for stability
        epsilon = 1e-7
        if v < epsilon: return epsilon
        if v > 1.0 - epsilon: return 1.0 - epsilon
        return v


class Submission(BaseModel):
    """A full set of predictions for a cycle."""
    cycle_id: str
    user_id: str
    predictions: List[Prediction]
    metadata: Optional[dict] = None
