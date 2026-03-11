from __future__ import annotations

import asyncpg
import structlog
from fastapi import APIRouter, Request

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/leaderboard")
async def get_leaderboard(request: Request, limit: int = 20):
    """Fetch the top contributors based on their aggregate performance."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT 
                u.display_name,
                AVG(s.log_loss) as avg_log_loss,
                AVG(s.ece) as avg_ece,
                COUNT(s.id) as submission_count,
                u.id as user_id
            FROM scores s
            JOIN users u ON s.user_id = u.id
            GROUP BY u.id, u.display_name
            ORDER BY avg_log_loss ASC
            LIMIT $1
            """,
            limit,
        )

    return [
        {
            "display_name": r["display_name"],
            "avg_log_loss": round(r["avg_log_loss"], 4) if r["avg_log_loss"] else None,
            "avg_ece": round(r["avg_ece"], 4) if r["avg_ece"] else None,
            "submission_count": r["submission_count"],
            "user_id": r["user_id"],
        }
        for r in rows
    ]


@router.get("/user/{user_id}/stats")
async def get_user_stats(user_id: str, request: Request):
    """Fetch detailed performance stats for a specific user."""
    pool: asyncpg.Pool = request.app.state.db_pool

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT 
                display_name,
                (SELECT COUNT(*) FROM scores WHERE user_id = $1) as total_submissions,
                (SELECT AVG(log_loss) FROM scores WHERE user_id = $1) as avg_log_loss,
                (SELECT AVG(ece) FROM scores WHERE user_id = $1) as avg_ece
            FROM users 
            WHERE id = $1
            """,
            user_id,
        )

    if not row:
        return {"error": "User not found"}

    return {
        "display_name": row["display_name"],
        "total_submissions": row["total_submissions"],
        "avg_log_loss": round(row["avg_log_loss"], 4) if row["avg_log_loss"] else None,
        "avg_ece": round(row["avg_ece"], 4) if row["avg_ece"] else None,
    }
