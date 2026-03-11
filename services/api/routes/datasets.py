from __future__ import annotations

import gzip
import logging
from uuid import UUID

import asyncpg
import structlog
from fastapi import APIRouter, HTTPException, Request, Response

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/datasets/{cycle_id}/features")
async def get_cycle_features(cycle_id: UUID, request: Request):
    """Fetch the feature set for a specific cycle."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT payload, payload_hash FROM cycle_features WHERE cycle_id = $1",
            cycle_id,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Features not found for this cycle")

    # Features are stored as compressed bytea (gzip)
    # We return them as-is with the correct content-encoding header
    return Response(
        content=row["payload"],
        media_type="application/octet-stream",
        headers={
            "Content-Encoding": "gzip",
            "X-Payload-Hash": row["payload_hash"],
            "Content-Disposition": f'attachment; filename="features_{cycle_id}.json.gz"'
        }
    )


@router.get("/datasets/history/{user_id}")
async def get_user_history(user_id: UUID, request: Request):
    """Fetch historical performance data for a user."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT c.closes_at as cycle_date, s.log_loss, s.ece, s.weight
            FROM scores s
            JOIN cycles c ON s.cycle_id = c.id
            WHERE s.user_id = $1
            ORDER BY c.closes_at DESC
            """,
            user_id,
        )

    return [
        {
            "cycle_date": r["cycle_date"].isoformat(),
            "log_loss": r["log_loss"],
            "ece": r["ece"],
            "weight": r["weight"],
        }
        for r in rows
    ]
