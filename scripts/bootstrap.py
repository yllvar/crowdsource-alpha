"""
Bootstrap script for CrowdQuant.
Creates a test user and ensures a cycle is active.
"""
import asyncio
import asyncpg
import uuid
import logging
from lib.config.settings import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bootstrap")

async def bootstrap():
    settings = get_settings()
    pool = await asyncpg.create_pool(
        dsn=settings.asyncpg_url,
        ssl="require" if "neon.tech" in settings.database_url else None,
    )

    async with pool.acquire() as conn:
        # 1. Create a test user
        user_id = uuid.uuid4()
        await conn.execute(
            "INSERT INTO users (id, email, display_name, api_key_hash) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING",
            user_id, "tester@crowdquant.io", "alpha_tester", "test-hash"
        )
        logger.info(f"Test user created/verified: {user_id}")

        # 2. Check for active cycle
        cycle = await conn.fetchrow("SELECT id FROM cycles WHERE status = 'OPEN' LIMIT 1")
        if not cycle:
            logger.info("No open cycle found. Creating one...")
            from datetime import datetime, timedelta, timezone
            now = datetime.now(tz=timezone.utc)
            closes_at = now + timedelta(hours=1)
            await conn.execute(
                "INSERT INTO cycles (opens_at, closes_at, status) VALUES ($1, $2, 'OPEN')",
                now, closes_at
            )
            cycle = await conn.fetchrow("SELECT id FROM cycles WHERE status = 'OPEN' LIMIT 1")
        
        logger.info(f"Active cycle: {cycle['id']}")
        
        print("\n" + "="*40)
        print("BOOTSTRAP SUCCESSFUL")
        print(f"User ID:  {user_id}")
        print(f"Cycle ID: {cycle['id']}")
        print("="*40)

    await pool.close()

if __name__ == "__main__":
    asyncio.run(bootstrap())
