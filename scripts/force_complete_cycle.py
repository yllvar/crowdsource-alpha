"""
CrowdQuant Platform — Force Complete Cycle.

Emergency script to force-complete a stuck cycle.
Use when the orchestrator is unable to complete a cycle normally.

Usage:
    python scripts/force_complete_cycle.py --cycle-id <UUID>
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from uuid import UUID

import asyncpg

from lib.config.settings import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


async def force_complete(cycle_id: UUID) -> None:
    """Force a cycle to COMPLETE status, building ensemble from existing scores."""
    settings = get_settings()

    pool = await asyncpg.create_pool(
        dsn=settings.asyncpg_url,
        min_size=1,
        max_size=2,
        ssl="require" if "neon.tech" in settings.database_url else None,
    )

    try:
        async with pool.acquire() as conn:
            # Check current status
            row = await conn.fetchrow(
                "SELECT status, submission_count FROM cycles WHERE id = $1",
                cycle_id,
            )

            if not row:
                logger.error("Cycle %s not found", cycle_id)
                return

            logger.info(
                "Cycle %s: status=%s, submissions=%d",
                cycle_id,
                row["status"],
                row["submission_count"],
            )

            if row["status"] == "COMPLETE":
                logger.info("Cycle already complete, nothing to do")
                return

            # Check how many submissions are scored
            scored = await conn.fetchval(
                """
                SELECT COUNT(*) FROM scores WHERE cycle_id = $1
                """,
                cycle_id,
            )
            total = await conn.fetchval(
                """
                SELECT COUNT(*) FROM submissions
                WHERE cycle_id = $1 AND deleted_at IS NULL
                """,
                cycle_id,
            )

            logger.info("Scored: %d / %d submissions", scored, total)

            if scored == 0:
                logger.warning("No scored submissions — completing without ensemble")
                await conn.execute(
                    """
                    UPDATE cycles SET status = 'COMPLETE', completed_at = NOW()
                    WHERE id = $1
                    """,
                    cycle_id,
                )
                logger.info("Cycle %s marked COMPLETE (no ensemble)", cycle_id)
                return

            # Build ensemble from existing scores
            logger.info("Building ensemble from %d scored submissions...", scored)
            from services.ensemble.engine import CalibratedEnsemble

            ensemble = CalibratedEnsemble(pool)
            signal = await ensemble.build_signal(cycle_id)

            # Mark complete
            await conn.execute(
                """
                UPDATE cycles SET status = 'COMPLETE', completed_at = NOW()
                WHERE id = $1
                """,
                cycle_id,
            )

            logger.info(
                "Cycle %s force-completed. Signal has %d predictions from %d contributors.",
                cycle_id,
                len(signal.predictions),
                signal.metadata.get("contributor_count", 0),
            )

            # Audit log
            await conn.execute(
                """
                INSERT INTO audit_log (actor, action, target_type, target_id, details)
                VALUES ('script:force_complete', 'FORCE_COMPLETE_CYCLE', 'cycle', $1,
                        $2::jsonb)
                """,
                cycle_id,
                f'{{"scored": {scored}, "total": {total}}}',
            )

    finally:
        await pool.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Force complete a stuck cycle")
    parser.add_argument("--cycle-id", required=True, type=str, help="UUID of the cycle")
    args = parser.parse_args()

    try:
        cycle_id = UUID(args.cycle_id)
    except ValueError:
        logger.error("Invalid UUID: %s", args.cycle_id)
        sys.exit(1)

    asyncio.run(force_complete(cycle_id))


if __name__ == "__main__":
    main()
