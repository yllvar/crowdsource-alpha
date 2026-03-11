"""
Unit tests for HMAC service-to-service authentication.

Tests ServiceAuth token generation, verification, expiry,
and replay attack prevention — no external dependencies required.
"""

from __future__ import annotations

import time
from unittest.mock import patch

import pytest

from lib.auth.service_auth import ServiceAuth, TOKEN_VALIDITY_SECONDS


@pytest.fixture
def auth():
    return ServiceAuth(secret="supersecretkey_32chars_minimum!!", service_name="api")


def test_token_generation_format(auth: ServiceAuth):
    """Generated token must be in 'timestamp:signature' format."""
    token = auth.generate_token()
    parts = token.split(":")
    assert len(parts) == 2
    ts, sig = parts
    assert ts.isdigit()
    assert len(sig) == 64  # SHA-256 hex digest


def test_token_verifies_immediately(auth: ServiceAuth):
    """Freshly generated token should pass verification."""
    token = auth.generate_token()
    assert auth.verify_token(token) is True


def test_expired_token_rejected(auth: ServiceAuth):
    """Token older than TOKEN_VALIDITY_SECONDS must be rejected."""
    past_time = int(time.time()) - TOKEN_VALIDITY_SECONDS - 10
    with patch("lib.auth.service_auth.time") as mock_time:
        mock_time.time.return_value = float(past_time)
        old_token = auth.generate_token()

    # Verify with real current time → must be rejected
    assert auth.verify_token(old_token) is False


def test_tampered_token_rejected(auth: ServiceAuth):
    """Modifying the signature portion must fail verification."""
    token = auth.generate_token()
    ts, _ = token.split(":")
    tampered = f"{ts}:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    assert auth.verify_token(tampered) is False


def test_wrong_format_rejected(auth: ServiceAuth):
    """Tokens without ':' separator must be rejected."""
    assert auth.verify_token("notavalidtoken") is False
    assert auth.verify_token("") is False
    assert auth.verify_token(":") is False


def test_cross_service_token_rejected():
    """Token generated for 'api' service must not validate for 'orchestrator'."""
    api_auth = ServiceAuth(secret="supersecretkey_32chars_minimum!!", service_name="api")
    orch_auth = ServiceAuth(secret="supersecretkey_32chars_minimum!!", service_name="orchestrator")

    api_token = api_auth.generate_token()
    # 'orchestrator' verifier uses different service name in HMAC message
    assert orch_auth.verify_token(api_token) is False


def test_short_secret_raises():
    """Secret shorter than 16 characters must raise ValueError."""
    with pytest.raises(ValueError, match="at least 16 characters"):
        ServiceAuth(secret="short", service_name="api")


def test_empty_service_name_raises():
    """Empty service name must raise ValueError."""
    with pytest.raises(ValueError, match="Service name must not be empty"):
        ServiceAuth(secret="supersecretkey_32chars_minimum!!", service_name="")
