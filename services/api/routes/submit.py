"""
CrowdQuant Platform — Submission Route.

POST /submit endpoint: validates, compresses, stores in Neon, and queues for scoring.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Header, HTTPException, Request

from lib.metrics.prometheus import (
    SUBMISSION_LATENCY,
    SUBMISSION_PAYLOAD_BYTES,
    SUBMISSIONS_TOTAL,
)
from services.api.schemas import SubmissionResponse, SubmissionSchema
from services.api.services.queue import RedisQueue
from services.api.services.validation import SubmissionValidator

logger = structlog.get_logger(__name__)

router = APIRouter()


@router.post("/submit", status_code=202, response_model=SubmissionResponse)
async def submit_prediction(
    request: Request,
    payload: SubmissionSchema,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        description="Unique key for idempotent submission",
    ),
    x_submission_hash: str | None = Header(
        None,
        alias="X-Submission-Hash",
        description="SHA-256 hash of raw payload for integrity check",
    ),
) -> SubmissionResponse:
    """Submit predictions for a cycle.

    This endpoint:
    1. Validates the submission (cycle state, user, duplicates, hash)
    2. Compresses and stores the payload in PostgreSQL (bytea)
    3. Queues a scoring job in Redis Streams
    4. Returns 202 Accepted with submission metadata

    All operations are idempotent via the Idempotency-Key header.
    """
    start_time = time.monotonic()

    # Get shared resources from app state
    db_pool = request.app.state.db_pool
    redis = request.app.state.redis

    # --- 1. Validate BEFORE queueing (fail fast) ---
    validator = SubmissionValidator(db_pool)
    validation = await validator.validate(
        payload_data=payload.model_dump(mode="json"),
        cycle_id=payload.cycle_id,
        user_id=payload.user_id,
        expected_hash=x_submission_hash,
    )

    if not validation.valid:
        SUBMISSIONS_TOTAL.labels(status="rejected").inc()
        raise HTTPException(
            status_code=400,
            detail={
                "status": "error",
                "error_type": validation.error_type,
                "errors": validation.errors,
            },
        )

    # --- 2. Store compressed payload in Neon (idempotent upsert) ---
    submitted_at = datetime.now(tz=timezone.utc)
    compressed_payload = validation.compressed_payload
    payload_size = len(compressed_payload)

    async with db_pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO submissions (id, cycle_id, user_id, payload, payload_hash, payload_size, metadata, submitted_at)
            VALUES ($1::uuid, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (id) DO NOTHING
            """,
            idempotency_key,
            payload.cycle_id,
            payload.user_id,
            compressed_payload,
            validation.payload_hash,
            payload_size,
            payload.metadata,
            submitted_at,
        )

        # Update cycle submission count
        await conn.execute(
            """
            UPDATE cycles SET submission_count = submission_count + 1
            WHERE id = $1 AND status = 'OPEN'
            """,
            payload.cycle_id,
        )

    # --- 3. Queue for scoring (Redis Streams) ---
    queue = RedisQueue(redis)
    await queue.add_job(
        stream="scoring_jobs",
        data={
            "submission_id": idempotency_key,
            "cycle_id": str(payload.cycle_id),
            "user_id": str(payload.user_id),
            "payload_hash": validation.payload_hash,
            "payload_size": payload_size,
            "submitted_at": submitted_at.isoformat(),
        },
    )

    # --- 4. Record metrics ---
    duration = time.monotonic() - start_time
    SUBMISSIONS_TOTAL.labels(status="accepted").inc()
    SUBMISSION_LATENCY.observe(duration)
    SUBMISSION_PAYLOAD_BYTES.observe(payload_size)

    logger.info(
        "submission.accepted",
        submission_id=idempotency_key,
        cycle_id=str(payload.cycle_id),
        user_id=str(payload.user_id),
        payload_size=payload_size,
        duration_ms=round(duration * 1000, 2),
    )

    return SubmissionResponse(
        status="accepted",
        submission_id=idempotency_key,
        cycle_id=str(payload.cycle_id),
        prediction_count=len(payload.predictions),
        payload_size_bytes=payload_size,
        submitted_at=submitted_at,
    )
