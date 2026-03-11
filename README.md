# CrowdQuant — Crowdsourced Alpha Platform

High-throughput, 60-minute cycle prediction platform where contributors submit ML forecasts, which are scored, ensembled, and served as calibrated trading signals.

## Architecture

```
Contributors (CLI/SDK)
    │
    ▼
┌────────────────┐     ┌────────────────┐     ┌────────────────┐
│  Submission API │────▶│  Redis Streams  │────▶│ Scoring Engine │
│  (FastAPI)      │     │  (Queue)        │     │ (Rust)         │
└────────┬───────┘     └────────────────┘     └───────┬────────┘
         │                                            │
         ▼                                            ▼
┌────────────────┐     ┌────────────────┐     ┌────────────────┐
│  Neon PostgreSQL│◀───│  Orchestrator   │────▶│ Ensemble Engine │
│  (Data + Blobs) │     │  (HA, 2 replicas)│    │ (Calibrated)    │
└────────────────┘     └────────────────┘     └────────────────┘
```

## Stack

| Component | Technology | Deployment |
|-----------|-----------|------------|
| Submission API | Python / FastAPI | Railway |
| Scoring Engine | Rust / Actix-Web | Railway |
| Orchestrator | Python / FastAPI | Railway (×2) |
| Ensemble Engine | Python / scikit-learn | Railway |
| Database | Neon PostgreSQL | Managed |
| Queue / Cache | Redis Streams | Railway |
| Frontend | Next.js | Vercel |

## Quick Start

### Prerequisites

- Python 3.11+
- Rust toolchain (`rustup`)
- Neon PostgreSQL database
- Railway Redis instance

### Setup

```bash
# Clone and install
git clone https://github.com/yllvar/saham-kita.git
cd saham-kita

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env with your Neon and Redis credentials

# Run database migrations
psql $DATABASE_URL -f migrations/001_foundation.sql
psql $DATABASE_URL -f migrations/002_gdpr.sql
```

### Run Services Locally

```bash
# Submission API (port 8000)
python -m services.api.main

# Orchestrator (port 8001)
python -m services.orchestrator.main

# Scoring Engine (port 8080)
cd services/scoring-core && cargo run
```

### Run Tests

```bash
pytest tests/ -v
```

## Project Structure

```
saham-kita/
├── services/
│   ├── api/              # FastAPI Submission API
│   ├── orchestrator/     # HA Cycle Orchestrator
│   ├── scoring-core/     # Rust Scoring Engine
│   └── ensemble/         # Calibrated Ensemble Engine
├── lib/                  # Shared libraries (config, auth, metrics)
├── migrations/           # PostgreSQL schema migrations
├── monitoring/           # Prometheus rules
├── scripts/              # Operational scripts
├── tests/                # Test suite
└── docs/                 # Runbooks and documentation
```

## Core SLAs

| Service | Availability | Latency (p95) |
|---------|-------------|---------------|
| Submission API | 99.95% | <100ms |
| Scoring Pipeline | 99.9% | <30 min/cycle |
| Signal API | 99.99% | <20ms |

## License

MIT
