"""
CrowdQuant Platform — Submission Validator.

Pre-queue validation for prediction submissions.
Catches schema/hash errors before consuming queue resources.
"""

from __future__ import annotations

import gzip
import hashlib
import logging
from dataclasses import dataclass
from uuid import UUID

import asyncpg
import orjson

from lib.metrics.prometheus import SUBMISSION_ERRORS

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of submission validation."""

    valid: bool
    error_type: str | None = None
    errors: list[str] | None = None
    compressed_payload: bytes | None = None
    payload_hash: str | None = None


class SubmissionValidator:
    """Validates prediction submissions before queueing.

    Checks:
    1. Cycle exists and is OPEN
    2. User exists and is active
    3. Payload hash matches header (integrity)
    4. No duplicate submission for this cycle+user
    """

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        self._pool = db_pool

    async def validate(
        self,
        payload_data: dict,
        cycle_id: UUID,
        user_id: UUID,
        expected_hash: str | None = None,
    ) -> ValidationResult:
        """Run all validation checks.

        Args:
            payload_data: Raw prediction data to validate
            cycle_id: Target cycle ID
            user_id: Submitting user ID
            expected_hash: SHA-256 hash from client for integrity check

        Returns:
            ValidationResult with compressed payload if valid
        """
        errors: list[str] = []

        async with self._pool.acquire() as conn:
            # 1. Check cycle exists and is OPEN
            cycle_status = await conn.fetchval(
                "SELECT status FROM cycles WHERE id = $1",
                cycle_id,
            )
            if cycle_status is None:
                errors.append(f"Cycle {cycle_id} does not exist")
                SUBMISSION_ERRORS.labels(reason="cycle_not_found").inc()
            elif cycle_status != "OPEN":
                errors.append(f"Cycle {cycle_id} is {cycle_status}, not accepting submissions")
                SUBMISSION_ERRORS.labels(reason="cycle_closed").inc()

            # 2. Check user exists and is active
            user_active = await conn.fetchval(
                "SELECT is_active FROM users WHERE id = $1",
                user_id,
            )
            if user_active is None:
                errors.append(f"User {user_id} does not exist")
                SUBMISSION_ERRORS.labels(reason="user_not_found").inc()
            elif not user_active:
                errors.append(f"User {user_id} is deactivated")
                SUBMISSION_ERRORS.labels(reason="user_inactive").inc()

            # 3. Check for duplicate submission
            existing = await conn.fetchval(
                """SELECT id FROM submissions 
                WHERE cycle_id = $1 AND user_id = $2 AND deleted_at IS NULL""",
                cycle_id,
                user_id,
            )
            if existing:
                errors.append(
                    f"Duplicate submission: user {user_id} already submitted to cycle {cycle_id}"
                )
                SUBMISSION_ERRORS.labels(reason="duplicate").inc()

        if errors:
            return ValidationResult(
                valid=False,
                error_type="validation_failed",
                errors=errors,
            )

        # 4. Serialize, hash, and compress the payload
        raw_bytes = orjson.dumps(payload_data)
        computed_hash = hashlib.sha256(raw_bytes).hexdigest()

        if expected_hash and expected_hash != computed_hash:
            SUBMISSION_ERRORS.labels(reason="hash_mismatch").inc()
            return ValidationResult(
                valid=False,
                error_type="hash_mismatch",
                errors=[
                    f"Payload hash mismatch: expected {expected_hash}, got {computed_hash}"
                ],
            )

        # Compress for storage (gzip level 6 — good balance)
        compressed = gzip.compress(raw_bytes, compresslevel=6)

        logger.info(
            "validation.passed",
            extra={
                "cycle_id": str(cycle_id),
                "user_id": str(user_id),
                "raw_size": len(raw_bytes),
                "compressed_size": len(compressed),
                "compression_ratio": f"{len(compressed) / len(raw_bytes):.2%}",
            },
        )

        return ValidationResult(
            valid=True,
            compressed_payload=compressed,
            payload_hash=computed_hash,
        )
