"""
CrowdQuant Platform — Calibrated Ensemble Engine.

Score-weighted ensemble with isotonic probability calibration.
Reads scored submissions from Neon, builds weighted average,
applies calibration, and publishes the signal.
"""

from __future__ import annotations

import gzip
import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import numpy as np
import orjson
import asyncpg
from sklearn.isotonic import IsotonicRegression

from lib.metrics.prometheus import (
    ENSEMBLE_CALIBRATION_ERROR,
    ENSEMBLE_LATENCY,
)

logger = logging.getLogger(__name__)

# Default calibration history window
DEFAULT_CALIBRATION_WINDOW = 10


@dataclass
class Signal:
    """Ensemble signal output."""

    cycle_id: UUID
    predictions: dict[str, float]
    metadata: dict[str, Any] = field(default_factory=dict)


class CalibratedEnsemble:
    """Score-weighted ensemble with isotonic probability calibration.

    Builds a weighted average of contributor predictions, with weights
    derived from recent scoring performance (exponential decay).
    Applies isotonic regression calibration when sufficient history exists.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        calibration_window: int = DEFAULT_CALIBRATION_WINDOW,
    ) -> None:
        self._pool = db_pool
        self._calibration_window = calibration_window
        self._calibrator = IsotonicRegression(out_of_bounds="clip")
        self._calibration_data: list[tuple[np.ndarray, np.ndarray]] = []

    async def build_signal(self, cycle_id: UUID) -> Signal:
        """Build an ensemble signal for a completed cycle.

        Steps:
        1. Fetch scored submissions + their prediction payloads
        2. Compute performance-based weights
        3. Build weighted average prediction
        4. Apply isotonic calibration (if enough history)
        5. Store signal in database
        """
        with ENSEMBLE_LATENCY.time():
            # 1. Fetch scores and payloads
            scores_data = await self._fetch_scored_submissions(cycle_id)

            if not scores_data:
                logger.warning(
                    "ensemble.no_scored_submissions",
                    extra={"cycle_id": str(cycle_id)},
                )
                return Signal(
                    cycle_id=cycle_id,
                    predictions={},
                    metadata={"contributor_count": 0, "error": "no_submissions"},
                )

            # 2. Compute weights from scoring performance
            weights = self._compute_weights(scores_data)

            # 3. Build weighted average
            raw_signal = self._weighted_average(scores_data, weights)

            # 4. Apply calibration if enough history
            calibration_applied = False
            calibrated_signal = raw_signal

            if len(self._calibration_data) >= self._calibration_window:
                calibrated_signal = self._apply_calibration(raw_signal)
                calibration_applied = True

                # Compute ECE quality metric
                ece = self._compute_ece(calibrated_signal)
                ENSEMBLE_CALIBRATION_ERROR.set(ece)

            # 5. Store signal
            signal = Signal(
                cycle_id=cycle_id,
                predictions=calibrated_signal,
                metadata={
                    "contributor_count": len(scores_data),
                    "calibration_applied": calibration_applied,
                    "version": "2.0",
                },
            )

            await self._persist_signal(signal)

            logger.info(
                "ensemble.signal_built",
                extra={
                    "cycle_id": str(cycle_id),
                    "contributors": len(scores_data),
                    "assets": len(calibrated_signal),
                    "calibrated": calibration_applied,
                },
            )

            return signal

    async def _fetch_scored_submissions(
        self, cycle_id: UUID
    ) -> list[dict[str, Any]]:
        """Fetch all scored submissions with their prediction payloads."""
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT sc.user_id, sc.log_loss, sc.brier_score, sc.weight,
                       s.payload
                FROM scores sc
                JOIN submissions s ON s.id = sc.submission_id
                WHERE sc.cycle_id = $1
                AND s.deleted_at IS NULL
                ORDER BY sc.weight DESC
                """,
                cycle_id,
            )

        results = []
        for row in rows:
            # Decompress payload
            raw = gzip.decompress(row["payload"])
            predictions = orjson.loads(raw)

            results.append({
                "user_id": row["user_id"],
                "log_loss": row["log_loss"],
                "brier_score": row["brier_score"],
                "weight": row["weight"],
                "predictions": predictions,
            })

        return results

    @staticmethod
    def _compute_weights(scores_data: list[dict[str, Any]]) -> np.ndarray:
        """Compute ensemble weights from scoring performance.

        Uses exponential decay based on log-loss: better scorers
        get exponentially more weight.
        """
        log_losses = np.array([
            s.get("log_loss", 1.0) or 1.0 for s in scores_data
        ])

        # Inverse log-loss with exponential weighting
        # Lower log-loss = higher weight
        raw_weights = np.exp(-log_losses)

        # Normalize to sum to 1
        total = raw_weights.sum()
        if total > 0:
            return raw_weights / total
        return np.ones(len(scores_data)) / len(scores_data)

    @staticmethod
    def _weighted_average(
        scores_data: list[dict[str, Any]],
        weights: np.ndarray,
    ) -> dict[str, float]:
        """Build weighted average prediction across all contributors."""
        # Collect all assets
        all_assets: set[str] = set()
        for s in scores_data:
            preds = s["predictions"]
            if isinstance(preds, list):
                for p in preds:
                    all_assets.add(p.get("asset", ""))
            elif isinstance(preds, dict):
                all_assets.update(preds.keys())

        # Compute weighted average per asset
        result: dict[str, float] = {}
        for asset in all_assets:
            if not asset:
                continue
            weighted_sum = 0.0
            weight_sum = 0.0

            for i, s in enumerate(scores_data):
                preds = s["predictions"]
                prob = None

                if isinstance(preds, list):
                    for p in preds:
                        if p.get("asset") == asset:
                            prob = p.get("probability")
                            break
                elif isinstance(preds, dict):
                    prob = preds.get(asset)

                if prob is not None:
                    weighted_sum += weights[i] * prob
                    weight_sum += weights[i]

            if weight_sum > 0:
                result[asset] = round(weighted_sum / weight_sum, 8)

        return result

    def _apply_calibration(self, predictions: dict[str, float]) -> dict[str, float]:
        """Apply isotonic regression calibration."""
        if not self._calibration_data:
            return predictions

        # Build training data from history
        x_train = np.concatenate([p for p, _ in self._calibration_data[-self._calibration_window:]])
        y_train = np.concatenate([a for _, a in self._calibration_data[-self._calibration_window:]])

        self._calibrator.fit(x_train, y_train)

        # Transform current predictions
        assets = list(predictions.keys())
        values = np.array([predictions[a] for a in assets])
        calibrated = self._calibrator.transform(values)

        return {asset: round(float(cal), 8) for asset, cal in zip(assets, calibrated)}

    @staticmethod
    def _compute_ece(predictions: dict[str, float], n_bins: int = 10) -> float:
        """Compute Expected Calibration Error.

        Uses equal-width binning of predicted probabilities.
        Returns 0.0 if insufficient data.
        """
        values = np.array(list(predictions.values()))
        if len(values) < n_bins:
            return 0.0

        # Simple ECE: average absolute deviation from bin means
        bins = np.linspace(0, 1, n_bins + 1)
        ece = 0.0
        for i in range(n_bins):
            mask = (values >= bins[i]) & (values < bins[i + 1])
            if mask.sum() > 0:
                bin_mean = values[mask].mean()
                bin_center = (bins[i] + bins[i + 1]) / 2
                ece += abs(bin_mean - bin_center) * mask.sum() / len(values)

        return round(float(ece), 6)

    async def _persist_signal(self, signal: Signal) -> None:
        """Store the ensemble signal in the database."""
        # Compress predictions
        raw = orjson.dumps(signal.predictions)
        compressed = gzip.compress(raw, compresslevel=6)

        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO signals (cycle_id, predictions, contributor_count,
                                     calibration_applied, calibration_error, metadata)
                VALUES ($1, $2, $3, $4, $5, $6)
                ON CONFLICT (cycle_id) DO UPDATE SET
                    predictions = EXCLUDED.predictions,
                    contributor_count = EXCLUDED.contributor_count,
                    calibration_applied = EXCLUDED.calibration_applied,
                    calibration_error = EXCLUDED.calibration_error,
                    metadata = EXCLUDED.metadata,
                    published_at = NOW()
                """,
                signal.cycle_id,
                compressed,
                signal.metadata.get("contributor_count", 0),
                signal.metadata.get("calibration_applied", False),
                signal.metadata.get("calibration_error"),
                orjson.dumps(signal.metadata).decode(),
            )
