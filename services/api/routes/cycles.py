from __future__ import annotations

import logging
from uuid import UUID

import asyncpg
import structlog
from fastapi import APIRouter, Depends, HTTPException, Request

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/cycle/active")
async def get_active_cycle(request: Request):
    """Fetch the currently active submission cycle."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, status, opens_at, closes_at, submission_count
            FROM cycles
            WHERE status = 'OPEN'
            ORDER BY closes_at ASC
            LIMIT 1
            """
        )

    if not row:
        raise HTTPException(status_code=404, detail="No active cycle found")

    return {
        "id": row["id"],
        "status": row["status"],
        "opens_at": row["opens_at"].isoformat(),
        "closes_at": row["closes_at"].isoformat(),
        "submission_count": row["submission_count"],
    }


@router.get("/cycle/{cycle_id}")
async def get_cycle(cycle_id: UUID, request: Request):
    """Fetch details for a specific cycle."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, status, opens_at, closes_at, submission_count FROM cycles WHERE id = $1",
            cycle_id,
        )

    if not row:
        raise HTTPException(status_code=404, detail="Cycle not found")

    return {
        "id": row["id"],
        "status": row["status"],
        "opens_at": row["opens_at"].isoformat(),
        "closes_at": row["closes_at"].isoformat(),
        "submission_count": row["submission_count"],
    }
