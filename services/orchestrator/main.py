"""
CrowdQuant Platform — Orchestrator Service Entry Point.

Runs the HA orchestrator with a cron-triggered cycle loop.
Exposes a health endpoint for Railway liveness probes.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator
from uuid import UUID

import asyncpg
import redis.asyncio as aioredis
import structlog
from fastapi import FastAPI

from lib.config.settings import get_settings
from services.orchestrator.ha_manager import HighAvailabilityOrchestrator

logger = structlog.get_logger(__name__)

# Cycle interval in minutes
CYCLE_INTERVAL_MINUTES = 60
CYCLE_CHECK_INTERVAL_SECONDS = 30


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Orchestrator lifecycle: start cycle loop on startup."""
    settings = get_settings()

    # Initialize connections
    pool = await asyncpg.create_pool(
        dsn=settings.asyncpg_url,
        min_size=2,
        max_size=5,
        command_timeout=60,
        ssl="require" if "neon.tech" in settings.database_url else None,
    )
    app.state.db_pool = pool

    redis_client = aioredis.from_url(
        settings.redis_url,
        decode_responses=False,
        socket_timeout=10,
        retry_on_timeout=True,
    )
    app.state.redis = redis_client

    orchestrator = HighAvailabilityOrchestrator(
        redis=redis_client,
        db_pool=pool,
        instance_id=settings.instance_id,
    )
    app.state.orchestrator = orchestrator

    # Start the cycle checking loop
    cycle_task = asyncio.create_task(
        _cycle_loop(orchestrator, pool),
        name="cycle_loop",
    )
    app.state.cycle_task = cycle_task

    logger.info(
        "orchestrator.started",
        instance=settings.instance_id,
        cycle_interval=f"{CYCLE_INTERVAL_MINUTES}m",
    )

    yield

    # Shutdown
    cycle_task.cancel()
    try:
        await cycle_task
    except asyncio.CancelledError:
        pass

    await pool.close()
    await redis_client.close()
    logger.info("orchestrator.stopped")


async def _cycle_loop(
    orchestrator: HighAvailabilityOrchestrator,
    pool: asyncpg.Pool,
) -> None:
    """Continuously check for cycles that need processing.

    Runs every 30 seconds. When a cycle's close time has passed
    and it's still OPEN, attempt to execute it (leader election
    happens inside run_cycle).
    """
    while True:
        try:
            now = datetime.now(tz=timezone.utc)

            async with pool.acquire() as conn:
                # Find cycles that should be closed and processed
                pending_cycles = await conn.fetch(
                    """
                    SELECT id FROM cycles
                    WHERE status = 'OPEN'
                    AND closes_at <= $1
                    ORDER BY closes_at ASC
                    LIMIT 5
                    """,
                    now,
                )

            for row in pending_cycles:
                cycle_id: UUID = row["id"]
                was_leader = await orchestrator.run_cycle(cycle_id)
                if was_leader:
                    logger.info(
                        "orchestrator.cycle_processed",
                        extra={"cycle_id": str(cycle_id)},
                    )

            # Auto-create next cycle if none exists
            next_cycle_id = await _ensure_next_cycle(pool, now)
            if next_cycle_id:
                # Ensure it has features
                await orchestrator.ingest_features_for_cycle(next_cycle_id)

        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("orchestrator.cycle_loop_error")

        await asyncio.sleep(CYCLE_CHECK_INTERVAL_SECONDS)


async def _ensure_next_cycle(pool: asyncpg.Pool, now: datetime) -> None:
    """Create the next cycle if no OPEN cycle exists.

    Cycles are 60-minute windows aligned to the hour.
    """
    async with pool.acquire() as conn:
        has_open = await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM cycles WHERE status = 'OPEN')"
        )

        if not has_open:
            # Create next hourly cycle
            next_open = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            next_close = next_open + timedelta(minutes=CYCLE_INTERVAL_MINUTES)

            await conn.execute(
                """
                INSERT INTO cycles (opens_at, closes_at, status)
                VALUES ($1, $2, 'OPEN')
                ON CONFLICT DO NOTHING
                """,
                next_open,
                next_close,
            )
            logger.info(
                "orchestrator.cycle_created",
                extra={
                    "opens_at": next_open.isoformat(),
                    "closes_at": next_close.isoformat(),
                },
            )
        
        # Return the currently open cycle ID
        return await conn.fetchval("SELECT id FROM cycles WHERE status = 'OPEN' ORDER BY closes_at ASC LIMIT 1")


def create_app() -> FastAPI:
    """Create the orchestrator FastAPI app (health endpoint only)."""
    settings = get_settings()

    app = FastAPI(
        title="CrowdQuant Orchestrator",
        description="HA Cycle Orchestrator",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )

    @app.get("/health")
    async def health_check() -> dict:
        health: dict = {
            "status": "ok",
            "instance": settings.instance_id,
            "role": "orchestrator",
        }

        # Check if cycle loop is running
        cycle_task = getattr(app.state, "cycle_task", None)
        if cycle_task and not cycle_task.done():
            health["cycle_loop"] = "running"
        else:
            health["cycle_loop"] = "stopped"
            health["status"] = "degraded"

        return health

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "services.orchestrator.main:app",
        host="0.0.0.0",
        port=8001,
        log_level=settings.log_level.lower(),
    )
