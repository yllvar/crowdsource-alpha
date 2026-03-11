"""
CrowdQuant Platform — Idempotency Middleware.

Prevents duplicate processing from client retries.
Uses Redis to store response caches keyed by Idempotency-Key header.
"""

from __future__ import annotations

import hashlib
import logging

import orjson
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)

# Cache TTL for idempotency keys (1 hour)
IDEMPOTENCY_TTL_SECONDS = 3600

# Only apply idempotency to these methods
IDEMPOTENT_METHODS = {"POST", "PUT", "PATCH"}


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Redis-backed idempotency middleware.

    When a request includes an `Idempotency-Key` header:
    1. Check Redis for a cached response
    2. If found, return the cached response immediately
    3. If not found, process the request and cache the response
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # Only apply to write methods
        if request.method not in IDEMPOTENT_METHODS:
            return await call_next(request)

        idempotency_key = request.headers.get("Idempotency-Key")
        if not idempotency_key:
            return await call_next(request)

        # Build cache key (scoped by path + method for safety)
        cache_key = self._build_cache_key(
            idempotency_key, request.method, request.url.path
        )

        # Try to get cached response
        redis = request.app.state.redis
        try:
            cached = await redis.get(cache_key)
            if cached:
                logger.info(
                    "idempotency.cache_hit",
                    extra={"key": idempotency_key[:8]},
                )
                cached_data = orjson.loads(cached)
                return Response(
                    content=cached_data["body"],
                    status_code=cached_data["status_code"],
                    headers=cached_data["headers"],
                    media_type="application/json",
                )
        except Exception:
            # Redis failure should not block the request
            logger.warning(
                "idempotency.redis_read_error",
                extra={"key": idempotency_key[:8]},
                exc_info=True,
            )

        # Process the request
        response = await call_next(request)

        # Cache successful responses only (2xx)
        if 200 <= response.status_code < 300:
            try:
                # Read response body
                body = b""
                async for chunk in response.body_iterator:
                    body += chunk if isinstance(chunk, bytes) else chunk.encode()

                cache_data = orjson.dumps(
                    {
                        "body": body.decode("utf-8"),
                        "status_code": response.status_code,
                        "headers": dict(response.headers),
                    }
                )

                await redis.setex(cache_key, IDEMPOTENCY_TTL_SECONDS, cache_data)
                logger.info(
                    "idempotency.cached",
                    extra={"key": idempotency_key[:8]},
                )

                # Return new response with the consumed body
                return Response(
                    content=body,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    media_type="application/json",
                )

            except Exception:
                logger.warning(
                    "idempotency.redis_write_error",
                    extra={"key": idempotency_key[:8]},
                    exc_info=True,
                )

        return response

    @staticmethod
    def _build_cache_key(idempotency_key: str, method: str, path: str) -> str:
        """Build a scoped cache key to prevent cross-endpoint collisions."""
        scope = f"{method}:{path}:{idempotency_key}"
        key_hash = hashlib.sha256(scope.encode()).hexdigest()[:16]
        return f"idempotency:{key_hash}"
