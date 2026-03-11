"""
CrowdQuant Platform — Prometheus Metrics Registry.

Centralized metric definitions for all services.
Import and use these metrics everywhere — they're process-global singletons.
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

# =============================================================================
# Submission API Metrics
# =============================================================================

SUBMISSIONS_TOTAL = Counter(
    "submissions_total",
    "Total submission attempts",
    labelnames=["status"],  # accepted, rejected, duplicate
)

SUBMISSION_ERRORS = Counter(
    "submission_errors_total",
    "Submission validation errors",
    labelnames=["reason"],  # schema, hash_mismatch, cycle_closed, rate_limit
)

SUBMISSION_PAYLOAD_BYTES = Histogram(
    "submission_payload_bytes",
    "Compressed payload size in bytes",
    buckets=[1_000, 10_000, 50_000, 100_000, 500_000, 1_000_000, 5_000_000],
)

SUBMISSION_LATENCY = Histogram(
    "submission_duration_seconds",
    "Time to process a submission request",
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5],
)

# =============================================================================
# Cycle Orchestrator Metrics
# =============================================================================

SUBMISSIONS_PER_CYCLE = Gauge(
    "submissions_per_cycle",
    "Number of submissions in current cycle",
    labelnames=["cycle_id"],
)

CYCLE_PHASE_DURATION = Histogram(
    "cycle_phase_duration_seconds",
    "Time spent in each cycle phase",
    labelnames=["phase"],  # open, scoring, ensembling, publish
    buckets=[60, 300, 600, 1800, 3600],
)

CYCLE_ERRORS = Counter(
    "cycle_errors_total",
    "Total cycle execution errors",
)

# =============================================================================
# Scoring Engine Metrics
# =============================================================================

SCORING_QUEUE_DEPTH = Gauge(
    "scoring_queue_depth",
    "Pending jobs in scoring queue",
    labelnames=["worker_type"],  # rust, python
)

SCORING_DURATION = Histogram(
    "scoring_duration_seconds",
    "Time to score a single submission",
    labelnames=["worker"],
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 5.0, 10.0],
)

SCORING_SUCCESS = Counter(
    "scoring_success_total",
    "Successfully scored submissions",
)

SCORING_ERRORS = Counter(
    "scoring_errors_total",
    "Scoring failures",
    labelnames=["reason"],  # invalid_data, transient, timeout
)

# =============================================================================
# Ensemble & Signal Metrics
# =============================================================================

ENSEMBLE_LATENCY = Histogram(
    "ensemble_duration_seconds",
    "Time to build ensemble signal",
    buckets=[0.1, 0.5, 1.0, 2.5, 5.0],
)

ENSEMBLE_CALIBRATION_ERROR = Gauge(
    "ensemble_calibration_error",
    "Expected Calibration Error (ECE) of final signal",
)

ENSEMBLE_SHARPE = Gauge(
    "ensemble_sharpe_ratio",
    "Paper-traded Sharpe ratio of ensemble signal",
)

SCORING_SUCCESS_RATE = Gauge(
    "scoring_success_rate",
    "Percentage of submissions successfully scored",
)

# =============================================================================
# System Health Metrics
# =============================================================================

API_REQUEST_LATENCY = Histogram(
    "api_request_duration_seconds",
    "HTTP request latency",
    labelnames=["method", "endpoint", "status_code"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
)

DB_QUERY_LATENCY = Histogram(
    "db_query_duration_seconds",
    "Database query latency",
    labelnames=["query_type"],  # select, insert, update
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.5],
)

REDIS_OPERATION_LATENCY = Histogram(
    "redis_operation_duration_seconds",
    "Redis operation latency",
    labelnames=["operation"],  # get, set, xadd, xread
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1],
)
