# Real-Time ML Feature Store & Serving Platform (checking/testing: change 2)

A production-style machine learning serving system that combines **event streaming, online feature retrieval, deterministic model routing, observability, and automated CI** in a containerized architecture.

The project is designed around a common ML-platform problem: turning continuously arriving application events into features that can be retrieved reliably at inference time, while keeping the prediction path measurable, testable, and reproducible.

## Engineering Highlights

- **Event-driven data pipeline** using Kafka for application events and PostgreSQL for persisted raw data.
- **Online feature serving** with Feast backed by Redis for low-latency feature retrieval.
- **FastAPI inference service** that retrieves online features, performs model inference, and returns prediction metadata.
- **Deterministic A/B model routing** using stable user hashing, allowing controlled rollout between model versions.
- **Production-style observability** with request IDs, structured request/error logging, Prometheus metrics, and PostgreSQL inference-event logging.
- **Containerized local environment** orchestrated with Docker Compose across Kafka, Redis, PostgreSQL, feature jobs, and serving services.
- **GitHub Actions CI** covering linting, unit tests, Docker image builds, service-readiness checks, and smoke tests.
- **Measured end-to-end serving latency:** **6.60 ms p50**, **8.11 ms p95**, and **9.87 ms p99** across 500 local requests.

## Architecture

```mermaid
flowchart LR
    A[Event Producer] -->|events| B[Kafka]
    B --> C[Raw Ingest]
    C --> D[(PostgreSQL)]
    B --> E[Streaming Feature Job]
    E --> F[(Redis)]
    D --> G[Batch Feature Job]
    G --> H[Feast Feature Repository]
    H --> F
    I[Client] -->|POST /predict| J[FastAPI Model Service]
    J -->|online feature lookup| H
    H -->|online store| F
    J --> K[Model v1 / v2]
    J -->|inference event| D
    J -->|metrics| L[Prometheus Endpoint]
```

## Prediction Flow

A request to `/predict` follows this path:

1. A request ID is propagated from `X-Request-ID` or generated automatically.
2. The user is assigned deterministically to model `v1` or `v2` using a stable hash-based rollout strategy.
3. The model service requests the required online features from Feast.
4. Feast retrieves the current feature values from Redis.
5. The selected scikit-learn model performs inference.
6. Prediction metadata, latency, model version, status, and errors are recorded in PostgreSQL.
7. Request-level metrics are exposed through Prometheus instrumentation.

## System Components

| Component | Technology | Responsibility |
|---|---|---|
| Event streaming | Kafka + ZooKeeper | Carries incoming application events between services |
| Event producer | FastAPI / Python | Generates events for the pipeline |
| Raw ingestion | Python | Consumes Kafka events and persists source data |
| Offline store | PostgreSQL | Stores raw data and inference-event records |
| Streaming features | Python + Kafka + Redis | Processes event streams into low-latency feature state |
| Batch features | Python + PostgreSQL | Computes batch-derived feature data |
| Feature store | Feast | Defines and serves model features consistently |
| Online store | Redis | Provides low-latency feature retrieval at inference time |
| Model serving | FastAPI + scikit-learn | Retrieves features, routes model versions, and serves predictions |
| Observability | Prometheus + structured logging | Tracks service health, latency, request IDs, and failures |
| Infrastructure | Docker Compose | Runs the distributed stack locally |
| CI | GitHub Actions | Linting, tests, container build, readiness, and smoke validation |

## Model Serving

### Health

```http
GET /health
```

Returns service health, smoke-test state, available model versions, and the configured rollout percentage.

### Prediction

```http
POST /predict
Content-Type: application/json

{
  "user_id": 1,
  "item_id": 1
}
```

A successful response includes the request ID, prediction, click probability, selected model version, and feature values used for inference.

The service also handles missing online features explicitly and records both successful and failed inference events for later inspection.

## Deterministic Model Routing

Model rollout is controlled through a stable hash of `user_id` rather than random assignment on every request. This keeps a user on the same model version and allows rollout percentage changes without request-by-request assignment noise.

The default rollout sends 20% of hash buckets to `v2`, configurable through `ROLLOUT_PERCENT`.

## Observability

The serving layer includes:

- request ID generation and propagation through `X-Request-ID`;
- structured request-completion and request-failure logs;
- per-request duration measurement;
- Prometheus instrumentation for the FastAPI service;
- PostgreSQL inference-event records containing model version, latency, prediction status, and error details;
- explicit handling and logging for missing online features and internal failures.

This makes it possible to correlate API behaviour with model routing and inference outcomes instead of treating the prediction endpoint as a black box.

## Performance Benchmark

The benchmark was run locally on **2026-07-08** using Docker Desktop with 16 vCPUs and approximately 7 GB allocated to the Linux engine.

Latency covers the full `/predict` path:

**model routing → Feast online feature retrieval from Redis → scikit-learn inference → PostgreSQL inference logging**

### Results — 500 requests

| Scope | Requests | Average | p50 | p95 | p99 | Min | Max |
|---|---:|---:|---:|---:|---:|---:|---:|
| Overall | 500 | 6.79 ms | **6.60 ms** | **8.11 ms** | **9.87 ms** | 5.81 ms | 15.18 ms |
| Model v1 | 250 | 6.73 ms | 6.56 ms | 7.73 ms | — | — | — |
| Model v2 | 250 | 6.86 ms | 6.65 ms | 8.28 ms | — | — | — |
| Warm requests | 499 | 6.78 ms | 6.60 ms | — | — | 5.81 ms | 14.19 ms |

Full methodology and results are documented in [`benchmark/RESULTS.md`](benchmark/RESULTS.md).

## CI Pipeline

GitHub Actions runs on pushes to `main` / `master` and on pull requests.

1. **Lint and unit test** — Python 3.11 setup, `ruff`, and `pytest`.
2. **Docker build** — builds the model-service image.
3. **Smoke test** — starts the service in smoke-test mode, polls `/health`, runs smoke tests, prints container logs on failure, and cleans up the container.

## Repository Structure

```text
.
├── .github/workflows/       # GitHub Actions CI
├── benchmark/               # Latency benchmark scripts and results
├── feature_store/           # Feast feature definitions/configuration
├── infra/                   # Docker Compose infrastructure
├── services/
│   ├── event_producer/      # Event generation
│   ├── raw_ingest/          # Kafka -> PostgreSQL ingestion
│   ├── feature_jobs/        # Batch and streaming feature computation
│   ├── model_service/       # FastAPI inference and observability
│   └── model_training/      # Trained model artifacts/workflow
├── tests/                   # Unit and smoke tests
└── README.md
```

## Running Locally

### Prerequisites

- Docker / Docker Compose
- Python 3.11 for local tooling
- Feast CLI if running feature-store commands from the host

### 1. Start the stack

```bash
docker compose -f infra/docker-compose.yml up -d --build
```

### 2. Generate source events

```bash
curl -X POST http://localhost:8000/generate-batch/1000
```

### 3. Compute batch features

```bash
docker compose -f infra/docker-compose.yml run --rm batch_features
```

### 4. Apply and materialize Feast features

```bash
cd feature_store
feast apply
feast materialize 2020-01-01T00:00:00 2030-01-01T00:00:00
```

### 5. Call the prediction API

```bash
curl -X POST http://localhost:8001/predict \
  -H "Content-Type: application/json" \
  -d '{"user_id": 1, "item_id": 1}'
```

### 6. Check service health

```bash
curl http://localhost:8001/health
```

## Local Networking Notes

| Environment | PostgreSQL | Redis |
|---|---|---|
| Host machine | `localhost:5433` | `localhost:6379` |
| Docker network | `postgres:5432` | `redis:6379` |

Inside a container, `localhost` refers to that container itself. Cross-service connections should use Docker Compose service names such as `postgres`, `redis`, and `kafka`.

## What This Project Demonstrates

This repository focuses less on model complexity and more on the engineering required to **serve ML reliably**:

- event-driven and distributed-system design;
- online/offline feature infrastructure;
- API and model-serving design;
- deterministic rollout strategies;
- caching and low-latency data access;
- observability and failure tracing;
- automated testing and CI;
- containerized service orchestration;
- performance measurement across the complete inference path.

The result is a compact example of the infrastructure between raw application events and a measurable, production-style ML inference API.
