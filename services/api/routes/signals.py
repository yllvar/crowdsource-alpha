"""
CrowdQuant Platform — Signal Routes.

GET /signal/latest and GET /signal/{cycle_id} endpoints.
Serves ensemble predictions with Redis caching for low latency.
"""

from __future__ import annotations

import gzip
from uuid import UUID

import orjson
import structlog
from fastapi import APIRouter, HTTPException, Request

from lib.metrics.prometheus import API_REQUEST_LATENCY

logger = structlog.get_logger(__name__)

router = APIRouter()

# Cache TTL for signals (5 minutes)
SIGNAL_CACHE_TTL = 300


@router.get("/signal/latest")
async def get_latest_signal(request: Request) -> dict:
    """Get the most recent published signal.

    First checks Redis cache, then falls back to PostgreSQL.
    Signals are cached for 5 minutes after first access.
    """
    redis = request.app.state.redis
    db_pool = request.app.state.db_pool

    # Try Redis cache first
    cached = await redis.get("signal:latest")
    if cached:
        logger.debug("signal.cache_hit", key="latest")
        return orjson.loads(cached)

    # Fall back to database
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT s.id, s.cycle_id, s.predictions, s.contributor_count,
                   s.calibration_applied, s.calibration_error,
                   s.metadata, s.published_at
            FROM signals s
            ORDER BY s.published_at DESC
            LIMIT 1
            """
        )

    if not row:
        raise HTTPException(status_code=404, detail="No signals published yet")

    signal_data = _format_signal(row)

    # Cache for next requests
    await redis.setex(
        "signal:latest",
        SIGNAL_CACHE_TTL,
        orjson.dumps(signal_data),
    )

    return signal_data


@router.get("/signal/{cycle_id}")
async def get_signal_by_cycle(request: Request, cycle_id: UUID) -> dict:
    """Get the published signal for a specific cycle.

    Args:
        cycle_id: UUID of the cycle to retrieve signal for
    """
    redis = request.app.state.redis
    db_pool = request.app.state.db_pool

    cache_key = f"signal:{cycle_id}"

    # Try Redis cache first
    cached = await redis.get(cache_key)
    if cached:
        logger.debug("signal.cache_hit", key=str(cycle_id))
        return orjson.loads(cached)

    # Fall back to database
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT s.id, s.cycle_id, s.predictions, s.contributor_count,
                   s.calibration_applied, s.calibration_error,
                   s.metadata, s.published_at
            FROM signals s
            WHERE s.cycle_id = $1
            """,
            cycle_id,
        )

    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"No signal found for cycle {cycle_id}",
        )

    signal_data = _format_signal(row)

    # Cache for next requests
    await redis.setex(cache_key, SIGNAL_CACHE_TTL, orjson.dumps(signal_data))

    return signal_data


def _format_signal(row) -> dict:
    """Format a database row into a signal response.

    Decompresses the prediction payload and structures the response.
    """
    # Decompress predictions from bytea
    predictions_raw = gzip.decompress(row["predictions"])
    predictions = orjson.loads(predictions_raw)

    return {
        "signal_id": str(row["id"]),
        "cycle_id": str(row["cycle_id"]),
        "predictions": predictions,
        "contributor_count": row["contributor_count"],
        "calibration_applied": row["calibration_applied"],
        "calibration_error": row["calibration_error"],
        "metadata": row["metadata"] or {},
        "published_at": row["published_at"].isoformat(),
    }
