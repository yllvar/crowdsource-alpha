"""
CrowdQuant Platform — API Schemas.

Pydantic models for request/response validation.
All inputs are validated before touching the queue or database.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class PredictionItem(BaseModel):
    """Single prediction for an asset."""

    asset: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Asset identifier (e.g., BTC-USD)",
        examples=["BTC-USD"],
    )
    probability: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Predicted probability (0.0 to 1.0)",
    )

    @field_validator("probability")
    @classmethod
    def validate_probability(cls, v: float) -> float:
        """Ensure probability is a valid number (not NaN/Inf)."""
        import math

        if math.isnan(v) or math.isinf(v):
            msg = "Probability must be a finite number between 0 and 1"
            raise ValueError(msg)
        return round(v, 8)  # Normalize precision


class SubmissionSchema(BaseModel):
    """Incoming prediction submission payload."""

    cycle_id: UUID = Field(
        ...,
        description="Target cycle ID for this submission",
    )
    user_id: UUID = Field(
        ...,
        description="Contributor user ID",
    )
    predictions: list[PredictionItem] = Field(
        ...,
        min_length=1,
        max_length=10_000,
        description="List of asset predictions",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional metadata (model version, notes)",
    )

    @field_validator("predictions")
    @classmethod
    def validate_unique_assets(cls, v: list[PredictionItem]) -> list[PredictionItem]:
        """Ensure no duplicate assets in a single submission."""
        assets = [p.asset for p in v]
        if len(assets) != len(set(assets)):
            duplicates = [a for a in assets if assets.count(a) > 1]
            msg = f"Duplicate assets in submission: {set(duplicates)}"
            raise ValueError(msg)
        return v


class SubmissionResponse(BaseModel):
    """Successful submission response."""

    status: str = "accepted"
    submission_id: str
    cycle_id: str
    prediction_count: int
    payload_size_bytes: int
    submitted_at: datetime


class ValidationErrorDetail(BaseModel):
    """Single validation error."""

    field: str
    message: str
    error_type: str


class ValidationErrorResponse(BaseModel):
    """Validation failure response."""

    status: str = "error"
    errors: list[ValidationErrorDetail]
