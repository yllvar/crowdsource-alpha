"""
Unit tests for submission validation logic.

Tests the SubmissionValidator class without a real database — uses
asyncpg mocks via unittest.mock to simulate DB responses.
"""

from __future__ import annotations

import gzip
import hashlib
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import orjson
import pytest

from services.api.services.validation import SubmissionValidator, ValidationResult


@pytest.fixture
def valid_payload():
    return {
        "cycle_id": str(uuid4()),
        "user_id": str(uuid4()),
        "predictions": [
            {"asset": "BTCUSDT", "probability": 0.72},
            {"asset": "ETHUSDT", "probability": 0.48},
            {"asset": "SOLUSDT", "probability": 0.61},
        ],
    }


@pytest.fixture
def mock_pool_factory():
    """Factory for a mock asyncpg Pool that can return configurable DB values."""

    def factory(cycle_status="OPEN", user_active=True, existing_submission=None):
        conn = AsyncMock()
        conn.fetchval = AsyncMock(side_effect=[cycle_status, user_active, existing_submission])
        conn.__aenter__ = AsyncMock(return_value=conn)
        conn.__aexit__ = AsyncMock(return_value=False)

        pool = MagicMock()
        pool.acquire = MagicMock(return_value=conn)
        return pool

    return factory


@pytest.mark.asyncio
async def test_valid_submission(valid_payload, mock_pool_factory):
    """Happy path: valid cycle, active user, no duplicate → should pass."""
    pool = mock_pool_factory(cycle_status="OPEN", user_active=True, existing_submission=None)
    validator = SubmissionValidator(db_pool=pool)

    cycle_id = uuid4()
    user_id = uuid4()

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=cycle_id,
        user_id=user_id,
    )

    assert result.valid is True
    assert result.compressed_payload is not None
    assert result.payload_hash is not None

    # Verify payload can be decompressed and matches
    decompressed = gzip.decompress(result.compressed_payload)
    data = orjson.loads(decompressed)
    assert data == valid_payload


@pytest.mark.asyncio
async def test_closed_cycle_rejected(valid_payload, mock_pool_factory):
    """Cycle in LOCKED/SCORING state should be rejected."""
    pool = mock_pool_factory(cycle_status="LOCKED", user_active=True, existing_submission=None)
    validator = SubmissionValidator(db_pool=pool)

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=uuid4(),
        user_id=uuid4(),
    )

    assert result.valid is False
    assert result.error_type == "validation_failed"
    assert any("not accepting submissions" in e for e in (result.errors or []))


@pytest.mark.asyncio
async def test_missing_cycle_rejected(valid_payload, mock_pool_factory):
    """Cycle that doesn't exist (fetchval returns None) should be rejected."""
    pool = mock_pool_factory(cycle_status=None, user_active=True, existing_submission=None)
    validator = SubmissionValidator(db_pool=pool)

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=uuid4(),
        user_id=uuid4(),
    )

    assert result.valid is False
    assert any("does not exist" in e for e in (result.errors or []))


@pytest.mark.asyncio
async def test_inactive_user_rejected(valid_payload, mock_pool_factory):
    """Deactivated user should be rejected."""
    pool = mock_pool_factory(cycle_status="OPEN", user_active=False, existing_submission=None)
    validator = SubmissionValidator(db_pool=pool)

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=uuid4(),
        user_id=uuid4(),
    )

    assert result.valid is False
    assert any("deactivated" in e for e in (result.errors or []))


@pytest.mark.asyncio
async def test_duplicate_submission_rejected(valid_payload, mock_pool_factory):
    """Second submission to same cycle by same user should be rejected."""
    pool = mock_pool_factory(
        cycle_status="OPEN",
        user_active=True,
        existing_submission=uuid4(),  # existing submission found
    )
    validator = SubmissionValidator(db_pool=pool)

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=uuid4(),
        user_id=uuid4(),
    )

    assert result.valid is False
    assert any("Duplicate" in e for e in (result.errors or []))


@pytest.mark.asyncio
async def test_hash_mismatch_rejected(valid_payload, mock_pool_factory):
    """Tampered payload (wrong client-supplied hash) should be rejected."""
    pool = mock_pool_factory(cycle_status="OPEN", user_active=True, existing_submission=None)
    validator = SubmissionValidator(db_pool=pool)

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=uuid4(),
        user_id=uuid4(),
        expected_hash="intentionally_wrong_hash",
    )

    assert result.valid is False
    assert result.error_type == "hash_mismatch"


@pytest.mark.asyncio
async def test_correct_hash_accepted(valid_payload, mock_pool_factory):
    """Submission with correct pre-computed hash should pass."""
    pool = mock_pool_factory(cycle_status="OPEN", user_active=True, existing_submission=None)
    validator = SubmissionValidator(db_pool=pool)

    raw = orjson.dumps(valid_payload)
    correct_hash = hashlib.sha256(raw).hexdigest()

    result = await validator.validate(
        payload_data=valid_payload,
        cycle_id=uuid4(),
        user_id=uuid4(),
        expected_hash=correct_hash,
    )

    assert result.valid is True
    assert result.payload_hash == correct_hash
