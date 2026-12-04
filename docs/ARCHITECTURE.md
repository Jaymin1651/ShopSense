# ShopSense architecture

ShopSense is a multi-vendor retail marketplace analytics platform: a FastAPI service over a relational database, analytics and machine-learning modules, an MLflow model registry, a workflow scheduler, and a Streamlit dashboard. Version 1.0.0.

## Components

```mermaid
flowchart TD
    U[Admins, vendors, shoppers] --> D[Streamlit dashboard<br/>dashboard/]
    D -->|REST + JWT| A[FastAPI API<br/>app/main.py, app/api, app/routers]
    A --> S[Analytics services<br/>app/services: intelligence, bi, executive]
    S --> M1[Inventory & forecasting<br/>app/inventory]
    S --> M2[Customer analytics & churn<br/>app/customer, app/customer_intelligence]
    S --> M3[Recommendations<br/>app/recommendation, app/recommendations]
    S --> M4[Revenue & benchmarking<br/>app/analytics]
    A --> DB[(PostgreSQL / SQLite<br/>orders, stock, events,<br/>snapshots, workflow runs, UAT)]
    S --> DB
    W[Scheduler<br/>app/scheduler] --> S
    W --> R[MLflow registry<br/>app/mlflow_tracking]
    A -->|loads production model| R
    W --> F[Reports<br/>app/reports: Excel, PDF]
    A --> F
    A --> L[Logs & monitoring<br/>app/monitoring]
```

| Component | Responsibility | Code |
| --- | --- | --- |
| Dashboard | Pages for each role; calls the API only | `dashboard/` |
| API | Authentication, role checks, validation, 77 endpoints | `app/main.py`, `app/api/`, `app/routers/` |
| Analytics services | Load data, run models, cache results | `app/services/` |
| Inventory | Stock status, turnover, forecasting, alerts, reorder plan | `app/inventory/` |
| Customers | Behaviour, K-Means segments, churn risk, 12-month value | `app/customer/`, `app/customer_intelligence/` |
| Recommendations | Hybrid recommender, segment picks | `app/recommendation/`, `app/recommendations/` |
| Revenue analysis | Growth, category mix, Pareto, cohorts, vendor benchmarking, executive KPIs | `app/analytics/`, `app/services/executive.py` |
| Snapshots | Versioned analytics results shared by all API processes | `app/analytics/snapshots.py`, table `analytics_snapshots` |
| Model registry | Experiments, versions, production/challenger aliases | `app/mlflow_tracking/` |
| Scheduler | Seven jobs with run history and retries | `app/scheduler/`, table `workflow_runs` |
| Reports | Business Excel/PDF, executive PDF | `app/reports/` |
| Monitoring | Logging, system status, model health | `app/monitoring/` |
| Acceptance testing | Questionnaire storage and scoring | `app/uat/`, table `uat_responses` |

## Data flow

1. **Write path.** Shoppers place orders through the API. In one database transaction, stock is decremented (with a row lock), the order and its lines are written, and an `inventory_movements` row records each change. Browsing events go to `interactions`.
2. **Data version.** One small query (counts and highest ids of orders, cancellations, lines, stock movements, events, products) fingerprints the data. Any change gives a new version.
3. **Live tier.** `/api/live/kpis` runs SQL aggregates, remembered only until the version changes, so it is always exact.
4. **Snapshot tier.** Heavier analytics (revenue, cohorts, benchmark, churn, segments, forecasts, executive) are stored with the version they were computed from. A stale snapshot is returned at once with `orders_behind`, and one background worker refreshes it (each key at most every 60 seconds; before queuing, a worker re-reads the database in case another worker already refreshed it). The `refresh_snapshots` job recomputes everything every 10 minutes.
5. **Models.** The scheduler trains models nightly, logs them to MLflow and promotes a version only if it is at least as good (champion/challenger). The API loads the `production` version and checks for a newer one every 60 seconds; without MLflow it trains in-process.
6. **Read path.** The dashboard calls the API with the user's token; vendors only receive their own rows; responses carry `Server-Timing`.

## Deployment view

| Target | Pieces | Files |
| --- | --- | --- |
| Laptop | Python venv, SQLite, `uvicorn` + `streamlit` | README Quick start |
| One server | PostgreSQL, API (2 workers), scheduler, MLflow UI, dashboard; restart automatically | `deployment/docker-compose.prod.yml` |
| Render | Managed PostgreSQL, API web service (scheduler inside), dashboard web service | `render.yaml`, `.github/workflows/deploy-render.yml` |
| CI | Tests, migrations, Docker builds on every push | `.github/workflows/ci.yml` |

Security: passwords hashed; JWT with a 32+ character secret required in production; role checks on every route; containers run as a non-root user; secrets only in environment variables.

## Scale

Measured on 106,844 transactions (53,708 orders, 4,300 customers) on 2 CPU cores: every pipeline within its operational limit, peak memory about 850 MB, totals equal to the source data to the cent (`reports/MILESTONE4_EVALUATION.md`). Analytics are vectorised pandas and SQL aggregates; no per-row Python loops on the read path.

## Folder structure

The plan's final architecture uses `backend/`; ShopSense keeps the package name `app/` (used by every import, migration and Dockerfile since Milestone 1). The mapping:

| Plan folder | ShopSense |
| --- | --- |
| `backend/api/` | `app/api/`, `app/routers/`, `app/main.py` |
| `backend/services/` | `app/services/` |
| `backend/models/` | `app/models.py` (database), `app/mlflow_tracking/` (ML models) |
| `backend/analytics/` | `app/analytics/`, `app/inventory/`, `app/customer/`, `app/customer_intelligence/`, `app/recommendation/` |
| `backend/monitoring/` | `app/monitoring/` |
| `backend/tests/` | `tests/` |
| `backend/config.py` | `app/config.py` |
| `dashboard/` | `dashboard/` (pages in `dashboard/pages/`) |
| `data/` | `data/` (demo data; `data/large/` for the 100k test, not committed) |
| `docs/` | `docs/` |
| `logs/` | `logs/` (created at run time, not committed) |
| `docker/` | `Dockerfile.api`, `Dockerfile.dashboard` at the root (Render's settings point there) |
| `reports/` | `reports/` (evaluations; `generated/` for scheduled reports) |
| `deployment/` | `deployment/` (production compose, env example, backup, smoke test) and `render.yaml` |
| `requirements.txt` | `requirements.txt`, `requirements-dashboard.txt`, `requirements-dev.txt` |
