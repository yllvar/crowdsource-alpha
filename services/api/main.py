"""
CrowdQuant Platform — Submission API.

FastAPI application for receiving contributor predictions.
Validates, compresses, stores in Neon, and queues for scoring.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import asyncpg
import redis.asyncio as aioredis
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from lib.config.settings import get_settings
from services.api.middleware.idempotency import IdempotencyMiddleware
from services.api.routes.cycles import router as cycles_router
from services.api.routes.datasets import router as datasets_router
from services.api.routes.history import router as history_router
from services.api.routes.leaderboard import router as leaderboard_router
from services.api.routes.signals import router as signals_router
from services.api.routes.submit import router as submit_router

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application startup/shutdown lifecycle manager."""
    settings = get_settings()

    # --- Startup ---
    logger.info(
        "api.starting",
        environment=settings.app_env.value,
        instance=settings.instance_id,
    )

    # Initialize PostgreSQL connection pool (Neon)
    try:
        pool = await asyncpg.create_pool(
            dsn=settings.asyncpg_url,
            min_size=2,
            max_size=10,
            command_timeout=30,
            ssl="require" if "neon.tech" in settings.database_url else None,
        )
        app.state.db_pool = pool
        logger.info("api.db_connected", host="neon")
    except Exception:
        logger.exception("api.db_connection_failed")
        raise

    # Initialize Redis connection (Railway)
    try:
        redis_client = aioredis.from_url(
            settings.redis_url,
            decode_responses=False,
            socket_timeout=5,
            socket_connect_timeout=5,
            retry_on_timeout=True,
        )
        await redis_client.ping()
        app.state.redis = redis_client
        logger.info("api.redis_connected")
    except Exception:
        logger.exception("api.redis_connection_failed")
        raise

    yield

    # --- Shutdown ---
    logger.info("api.shutting_down")

    if hasattr(app.state, "db_pool") and app.state.db_pool:
        await app.state.db_pool.close()
        logger.info("api.db_disconnected")

    if hasattr(app.state, "redis") and app.state.redis:
        await app.state.redis.close()
        logger.info("api.redis_disconnected")


def create_app() -> FastAPI:
    """Factory function for the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="CrowdQuant Submission API",
        description="High-throughput prediction submission and signal delivery",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    # CORS (restrictive in production)
    allowed_origins = (
        ["https://crowdquant.io", "https://www.crowdquant.io"]
        if settings.is_production
        else ["*"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    # Idempotency middleware (uses Redis from app.state)
    app.add_middleware(IdempotencyMiddleware)

    # Routes
    app.include_router(submit_router, tags=["Submissions"])
    app.include_router(cycles_router, tags=["Cycles"])
    app.include_router(datasets_router, tags=["Datasets"])
    app.include_router(history_router, tags=["History"])
    app.include_router(leaderboard_router, tags=["Leaderboard"])
    app.include_router(signals_router, tags=["Signals"])

    # Prometheus metrics endpoint
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    # Health check
    @app.get("/health", tags=["System"])
    async def health_check() -> dict:
        """Liveness probe for Railway."""
        health: dict = {"status": "ok", "instance": settings.instance_id}

        # Check DB connectivity
        try:
            async with app.state.db_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            health["database"] = "connected"
        except Exception:
            health["database"] = "disconnected"
            health["status"] = "degraded"

        # Check Redis connectivity
        try:
            await app.state.redis.ping()
            health["redis"] = "connected"
        except Exception:
            health["redis"] = "disconnected"
            health["status"] = "degraded"

        return health

    return app


# Application instance for uvicorn
app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "services.api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=not settings.is_production,
        log_level=settings.log_level.lower(),
    )
