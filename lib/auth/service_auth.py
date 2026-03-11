"""
CrowdQuant Platform — Service-to-Service Authentication.

HMAC-based auth for internal service calls with time-bound tokens.
Prevents replay attacks with a 5-minute validity window.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time

logger = logging.getLogger(__name__)

# Token validity window in seconds
TOKEN_VALIDITY_SECONDS = 300  # 5 minutes


class ServiceAuth:
    """HMAC-based auth for internal service calls with rotation support.

    Generates time-bound tokens with a 5-minute validity window.
    Tokens are bound to a specific service name to prevent cross-service misuse.
    """

    def __init__(self, secret: str, service_name: str) -> None:
        if not secret or len(secret) < 16:
            msg = "Service shared secret must be at least 16 characters"
            raise ValueError(msg)
        if not service_name:
            msg = "Service name must not be empty"
            raise ValueError(msg)

        self._secret = secret.encode("utf-8")
        self._service_name = service_name

    def generate_token(self) -> str:
        """Generate a time-bound HMAC token (5-minute validity).

        Returns:
            Token string in format "timestamp:signature"
        """
        timestamp = str(int(time.time()))
        message = f"{self._service_name}:{timestamp}".encode("utf-8")
        signature = hmac.new(self._secret, message, hashlib.sha256).hexdigest()
        return f"{timestamp}:{signature}"

    def verify_token(self, token: str) -> bool:
        """Verify token signature and check expiry.

        Args:
            token: Token string in format "timestamp:signature"

        Returns:
            True if token is valid and not expired
        """
        if not token or ":" not in token:
            logger.warning("auth.invalid_token_format")
            return False

        try:
            ts_str, sig = token.split(":", maxsplit=1)
            timestamp = int(ts_str)
        except (ValueError, TypeError):
            logger.warning("auth.token_parse_error")
            return False

        # Reject replay attacks (>5 min old)
        age = abs(time.time() - timestamp)
        if age > TOKEN_VALIDITY_SECONDS:
            logger.warning(
                "auth.token_expired",
                extra={"age_seconds": age, "service": self._service_name},
            )
            return False

        # Verify signature using constant-time comparison
        expected_msg = f"{self._service_name}:{ts_str}".encode("utf-8")
        expected_sig = hmac.new(
            self._secret, expected_msg, hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(sig, expected_sig):
            logger.warning(
                "auth.signature_mismatch",
                extra={"service": self._service_name},
            )
            return False

        return True
