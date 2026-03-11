"""
Unit tests for the CalibratedEnsemble engine.

Tests weight computation, weighted averaging, ECE calculation,
and isotonic calibration — no real database required.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import numpy as np
import pytest

from services.ensemble.engine import CalibratedEnsemble, Signal


@pytest.fixture
def mock_pool():
    pool = MagicMock()
    pool.acquire = MagicMock()
    return pool


@pytest.fixture
def ensemble(mock_pool):
    return CalibratedEnsemble(db_pool=mock_pool, calibration_window=3)


# ──────────────────────────────────────────────
# Weight computation tests
# ──────────────────────────────────────────────

def test_weights_sum_to_one(ensemble):
    """Normalized weights must sum to 1.0."""
    scores_data = [
        {"log_loss": 0.3, "brier_score": 0.2, "weight": 1.0, "predictions": []},
        {"log_loss": 0.5, "brier_score": 0.3, "weight": 0.8, "predictions": []},
        {"log_loss": 0.8, "brier_score": 0.4, "weight": 0.5, "predictions": []},
    ]
    weights = CalibratedEnsemble._compute_weights(scores_data)
    assert abs(weights.sum() - 1.0) < 1e-9


def test_lower_log_loss_gets_higher_weight(ensemble):
    """Contributor with lower log-loss should receive a higher weight."""
    scores_data = [
        {"log_loss": 0.2, "predictions": []},  # best
        {"log_loss": 0.9, "predictions": []},  # worst
    ]
    weights = CalibratedEnsemble._compute_weights(scores_data)
    assert weights[0] > weights[1]


def test_equal_log_losses_equal_weights(ensemble):
    """Identical log-losses should produce equal weights."""
    scores_data = [
        {"log_loss": 0.5, "predictions": []},
        {"log_loss": 0.5, "predictions": []},
        {"log_loss": 0.5, "predictions": []},
    ]
    weights = CalibratedEnsemble._compute_weights(scores_data)
    assert np.allclose(weights, [1/3, 1/3, 1/3])


# ──────────────────────────────────────────────
# Weighted average tests
# ──────────────────────────────────────────────

def test_weighted_average_single_contributor():
    """With a single contributor, the output should equal their predictions."""
    scores_data = [
        {
            "log_loss": 0.3,
            "predictions": [
                {"asset": "BTCUSDT", "probability": 0.72},
                {"asset": "ETHUSDT", "probability": 0.45},
            ],
        }
    ]
    weights = np.array([1.0])
    result = CalibratedEnsemble._weighted_average(scores_data, weights)

    assert abs(result["BTCUSDT"] - 0.72) < 1e-6
    assert abs(result["ETHUSDT"] - 0.45) < 1e-6


def test_weighted_average_two_contributors():
    """Two equal-weight contributors → simple mean of their predictions."""
    scores_data = [
        {
            "log_loss": 0.5,
            "predictions": [{"asset": "BTCUSDT", "probability": 0.6}],
        },
        {
            "log_loss": 0.5,
            "predictions": [{"asset": "BTCUSDT", "probability": 0.4}],
        },
    ]
    weights = np.array([0.5, 0.5])
    result = CalibratedEnsemble._weighted_average(scores_data, weights)

    assert abs(result["BTCUSDT"] - 0.5) < 1e-6


def test_weighted_average_partial_coverage():
    """An asset covered by only one contributor should still appear in the output."""
    scores_data = [
        {
            "log_loss": 0.3,
            "predictions": [
                {"asset": "BTCUSDT", "probability": 0.7},
                {"asset": "SOLUSDT", "probability": 0.55},
            ],
        },
        {
            "log_loss": 0.5,
            "predictions": [
                {"asset": "BTCUSDT", "probability": 0.6},
                # SOLUSDT not covered by contributor 2
            ],
        },
    ]
    weights = CalibratedEnsemble._compute_weights(scores_data)
    result = CalibratedEnsemble._weighted_average(scores_data, weights)

    assert "SOLUSDT" in result
    assert "BTCUSDT" in result


# ──────────────────────────────────────────────
# ECE tests
# ──────────────────────────────────────────────

def test_ece_zero_for_empty_predictions():
    """ECE with insufficient data should return 0.0."""
    result = CalibratedEnsemble._compute_ece({})
    assert result == 0.0


def test_ece_low_for_well_spread_predictions():
    """ECE should be low for evenly distributed probabilities."""
    # 20 predictions spread from 0.05 to 0.95 in steps of 0.05
    preds = {f"ASSET_{i}": 0.05 + i * 0.05 for i in range(19)}
    ece = CalibratedEnsemble._compute_ece(preds)
    # Should be under 0.1 for a reasonably uniform distribution
    assert ece < 0.1


def test_ece_returns_float(ensemble):
    """ECE must always return a float."""
    preds = {f"ASSET_{i}": float(i % 10) / 10 for i in range(20)}
    ece = CalibratedEnsemble._compute_ece(preds)
    assert isinstance(ece, float)
