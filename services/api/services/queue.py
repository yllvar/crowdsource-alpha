"""
CrowdQuant Platform — Redis Streams Queue.

Manages the scoring job queue using Redis Streams.
Consumer groups enable parallel processing across multiple workers.
"""

from __future__ import annotations

import logging
from typing import Any

import redis.asyncio as aioredis

from lib.metrics.prometheus import REDIS_OPERATION_LATENCY, SCORING_QUEUE_DEPTH

logger = logging.getLogger(__name__)

# Default stream names
SCORING_STREAM = "scoring_jobs"
DLQ_STREAM = "scoring_dlq"

# Maximum stream length (auto-trimming)
MAX_STREAM_LENGTH = 100_000


class RedisQueue:
    """Redis Streams-based job queue with consumer group support.

    Provides:
    - Job submission to scoring stream
    - Consumer group management
    - Dead letter queue for failed jobs
    - Queue depth monitoring
    """

    def __init__(self, redis: aioredis.Redis) -> None:
        self._redis = redis

    async def initialize(self) -> None:
        """Create consumer groups if they don't exist.

        Safe to call multiple times — ignores 'group already exists' errors.
        """
        try:
            await self._redis.xgroup_create(
                SCORING_STREAM,
                "scoring_workers",
                id="0",
                mkstream=True,
            )
            logger.info("queue.consumer_group_created", extra={"stream": SCORING_STREAM})
        except aioredis.ResponseError as e:
            if "BUSYGROUP" in str(e):
                logger.debug("queue.consumer_group_exists")
            else:
                raise

    async def add_job(
        self,
        stream: str,
        data: dict[str, Any],
    ) -> str:
        """Add a job to a Redis Stream.

        Args:
            stream: Stream name
            data: Job data (all values must be strings or bytes)

        Returns:
            Stream entry ID
        """
        # Convert all values to strings for Redis
        encoded_data = {k: str(v) for k, v in data.items()}

        with REDIS_OPERATION_LATENCY.labels(operation="xadd").time():
            entry_id = await self._redis.xadd(
                stream,
                encoded_data,
                maxlen=MAX_STREAM_LENGTH,
                approximate=True,
            )

        logger.info(
            "queue.job_added",
            extra={"stream": stream, "entry_id": entry_id},
        )
        return entry_id

    async def send_to_dlq(
        self,
        original_data: dict[str, Any],
        error_message: str,
    ) -> str:
        """Send a failed job to the dead letter queue.

        Args:
            original_data: Original job data
            error_message: Reason for failure

        Returns:
            DLQ entry ID
        """
        dlq_data = {
            **{k: str(v) for k, v in original_data.items()},
            "error": error_message,
        }

        entry_id = await self._redis.xadd(
            DLQ_STREAM,
            dlq_data,
            maxlen=10_000,
            approximate=True,
        )

        logger.warning(
            "queue.sent_to_dlq",
            extra={"entry_id": entry_id, "error": error_message[:200]},
        )
        return entry_id

    async def get_queue_depth(self, stream: str = SCORING_STREAM) -> int:
        """Get the number of pending messages in a stream."""
        with REDIS_OPERATION_LATENCY.labels(operation="xlen").time():
            depth = await self._redis.xlen(stream)

        SCORING_QUEUE_DEPTH.labels(worker_type="all").set(depth)
        return depth
