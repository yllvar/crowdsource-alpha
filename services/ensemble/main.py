"""
CrowdQuant Platform — Ensemble Service.

FastAPI wrapper around the CalibratedEnsemble engine.
Exposes endpoints for building ensemble signals on demand
and retrieving the latest signal for a cycle.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from uuid import UUID

import asyncpg
import structlog
from fastapi import FastAPI, HTTPException, Request
from prometheus_client import make_asgi_app

from lib.config.settings import get_settings
from services.ensemble.engine import CalibratedEnsemble

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifecycle manager."""
    settings = get_settings()

    logger.info(
        "ensemble.starting",
        environment=settings.app_env.value,
        instance=settings.instance_id,
    )

    # Initialize PostgreSQL pool (Neon)
    try:
        pool = await asyncpg.create_pool(
            dsn=settings.asyncpg_url,
            min_size=2,
            max_size=5,
            command_timeout=60,
            ssl="require" if "neon.tech" in settings.database_url else None,
        )
        app.state.db_pool = pool
        app.state.ensemble = CalibratedEnsemble(db_pool=pool)
        logger.info("ensemble.db_connected")
    except Exception:
        logger.exception("ensemble.db_connection_failed")
        raise

    yield

    # Shutdown
    logger.info("ensemble.shutting_down")
    if hasattr(app.state, "db_pool") and app.state.db_pool:
        await app.state.db_pool.close()


def create_app() -> FastAPI:
    """Factory function for the Ensemble service."""
    settings = get_settings()

    app = FastAPI(
        title="CrowdQuant Ensemble Service",
        description="Calibrated ensemble signal builder",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    # Prometheus metrics
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    @app.get("/health", tags=["System"])
    async def health_check() -> dict:
        """Liveness probe."""
        health: dict = {"status": "ok", "service": "ensemble"}
        try:
            async with app.state.db_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            health["database"] = "connected"
        except Exception:
            health["database"] = "disconnected"
            health["status"] = "degraded"
        return health

    @app.post("/ensemble/build/{cycle_id}", tags=["Ensemble"])
    async def build_ensemble(cycle_id: UUID, request: Request) -> dict:
        """Trigger ensemble building for a specific cycle.

        Called by the Orchestrator after scoring is complete.
        Uses HMAC service-to-service auth in production.
        """
        ensemble: CalibratedEnsemble = request.app.state.ensemble

        logger.info("ensemble.build_requested", extra={"cycle_id": str(cycle_id)})

        try:
            signal = await ensemble.build_signal(cycle_id)
        except Exception:
            logger.exception(
                "ensemble.build_failed", extra={"cycle_id": str(cycle_id)}
            )
            raise HTTPException(status_code=500, detail="Ensemble build failed")

        return {
            "cycle_id": str(signal.cycle_id),
            "asset_count": len(signal.predictions),
            "contributor_count": signal.metadata.get("contributor_count", 0),
            "calibration_applied": signal.metadata.get("calibration_applied", False),
        }

    @app.get("/ensemble/signal/{cycle_id}", tags=["Ensemble"])
    async def get_signal(cycle_id: UUID, request: Request) -> dict:
        """Retrieve the built signal for a cycle."""
        pool: asyncpg.Pool = request.app.state.db_pool

        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT predictions, contributor_count, calibration_applied,
                       calibration_error, metadata, published_at
                FROM signals WHERE cycle_id = $1
                """,
                cycle_id,
            )

        if not row:
            raise HTTPException(status_code=404, detail="Signal not found")

        import gzip
        import orjson

        predictions = orjson.loads(gzip.decompress(row["predictions"]))

        return {
            "cycle_id": str(cycle_id),
            "predictions": predictions,
            "contributor_count": row["contributor_count"],
            "calibration_applied": row["calibration_applied"],
            "calibration_error": row["calibration_error"],
            "published_at": row["published_at"].isoformat() if row["published_at"] else None,
        }

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "services.ensemble.main:app",
        host="0.0.0.0",
        port=8002,
        reload=not settings.is_production,
        log_level=settings.log_level.lower(),
    )
