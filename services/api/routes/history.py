"""User submission history routes."""
from __future__ import annotations

from uuid import UUID

import asyncpg
import structlog
from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/history/{user_id}")
async def get_submission_history(user_id: UUID, request: Request, limit: int = 50):
    """Fetch submission history for a specific user with scoring details."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT
                sub.id          AS submission_id,
                c.id            AS cycle_id,
                c.status        AS cycle_status,
                sub.created_at  AS submitted_at,
                sc.log_loss,
                sc.ece,
                sc.brier_score,
                sc.weight
            FROM submissions sub
            JOIN cycles c  ON sub.cycle_id = c.id
            LEFT JOIN scores sc ON sc.submission_id = sub.id
            WHERE sub.user_id = $1
              AND sub.deleted_at IS NULL
            ORDER BY sub.created_at DESC
            LIMIT $2
            """,
            user_id,
            limit,
        )

    return [
        {
            "submission_id": str(r["submission_id"]),
            "cycle_id": str(r["cycle_id"]),
            "cycle_status": r["cycle_status"],
            "submitted_at": r["submitted_at"].isoformat() if r["submitted_at"] else None,
            "log_loss": float(r["log_loss"]) if r["log_loss"] is not None else None,
            "ece": float(r["ece"]) if r["ece"] is not None else None,
            "brier_score": float(r["brier_score"]) if r["brier_score"] is not None else None,
            "weight": float(r["weight"]) if r["weight"] is not None else None,
            "status": "SCORED" if r["log_loss"] is not None else "PENDING",
        }
        for r in rows
    ]
