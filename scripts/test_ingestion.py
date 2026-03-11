import asyncio
import logging
import uuid
from lib.config.settings import get_settings
from services.orchestrator.ha_manager import HighAvailabilityOrchestrator
import asyncpg
import redis.asyncio as aioredis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test")

async def test_ingestion():
    settings = get_settings()
    
    # Setup connections
    pool = await asyncpg.create_pool(
        dsn=settings.asyncpg_url,
        ssl="require" if "neon.tech" in settings.database_url else None,
    )
    redis = aioredis.from_url(settings.redis_url)
    
    orchestrator = HighAvailabilityOrchestrator(
        redis=redis,
        db_pool=pool,
        instance_id="test-instance"
    )

    # 1. Ensure we have an active cycle
    async with pool.acquire() as conn:
        cycle = await conn.fetchrow("SELECT id FROM cycles WHERE status = 'OPEN' ORDER BY closes_at ASC LIMIT 1")
    
    if not cycle:
        logger.error("No active cycle found. Please run bootstrap.py first.")
        return

    cycle_id = cycle["id"]
    logger.info(f"Testing ingestion for cycle {cycle_id}")

    # 2. Run ingestion
    success = await orchestrator.ingest_features_for_cycle(cycle_id)
    
    if success:
        logger.info("Ingestion successful! Checking database...")
        async with pool.acquire() as conn:
            feat = await conn.fetchrow("SELECT feature_count, generated_at FROM cycle_features WHERE cycle_id = $1", cycle_id)
            if feat:
                logger.info(f"Found {feat['feature_count']} features in Neon, generated at {feat['generated_at']}")
            else:
                logger.error("Features not found in database despite success reported.")
    else:
        logger.error("Ingestion failed.")

    await pool.close()
    await redis.close()

if __name__ == "__main__":
    asyncio.run(test_ingestion())
