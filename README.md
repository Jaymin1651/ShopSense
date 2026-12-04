# ShopSense — Multi-Vendor E-Commerce Analytics Platform

A solo college project based on my October 2026 ShopSense concept. The application pairs a **FastAPI + PostgreSQL** marketplace backend with a **Streamlit + Plotly** administrative/vendor/customer web interface. Includes Docker Compose, initial Alembic migration, role-based JWT authentication, automated tests, and optional Render deployment hooks.

> **Scope:** This is a demonstration / academic MVP, not a finished financial marketplace. Checkout **records orders without charging cards**. GMV is order-item value, not collected cash, recognized revenue, or profit. Milestone 2 adds a trained weekly demand forecaster, K-Means customer segments and a collaborative-filtering recommender; their accuracy is measured on held-out data in [the evaluation report](reports/MILESTONE2_EVALUATION.md), including the target that is not met. See [Roadmap](docs/ROADMAP.md) for advanced functionality required by the source concept.

## Quick start with Docker (recommended)

Requires Docker and Docker Compose.

```bash
cp .env.example .env
# Edit .env with your own strong credentials and JWT_SECRET
# You can generate JWT_SECRET with: python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up --build -d
# Admin is bootstrapped automatically on first container start from ADMIN_EMAIL/ADMIN_PASSWORD in .env.
# Re-running this manually is safe and will not reset an existing password:
docker compose exec api python -m scripts.bootstrap_admin
# Optional synthetic demo data (development only):
docker compose exec api python -m scripts.seed_demo
```

- Dashboard: **http://localhost:8501**
- OpenAPI API documentation: **http://localhost:8000/docs**
- API health: **http://localhost:8000/health**
- Check logs: `docker compose logs -f api`
- Shut down: `docker compose down` (keeps your database volume)
- Delete demo volume: `docker compose down -v` (**erases all data**)

The demo script prints three synthetic demo login accounts. Don't seed production; all real passwords must be changed before exposure.

## Run without Docker (SQLite development)

Use Python 3.12+ and create a virtual environment:

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux: source .venv/bin/activate
pip install -r requirements-dev.txt -r requirements-dashboard.txt
# SQLite is the default DATABASE_URL for local development.
alembic upgrade head
# Set ADMIN_EMAIL and ADMIN_PASSWORD, then:
python -m scripts.bootstrap_admin
uvicorn app.main:app --reload
# Separate terminal:
streamlit run dashboard/dashboard.py
```

For PostgreSQL locally, use Docker Compose. To run tests independently of a running server:

```bash
pytest -q
```

## What works today

| Area | Features |
| --- | --- |
| Identity | Customer/vendor self-registration, admin bootstrap, JWT login, role permissions |
| Vendor operations | Pending application, approval/rejection/suspension, vendor-specific access |
| Catalog & inventory | Public catalog, vendor product creation and editing, stock updates, immutable stock movement records |
| Customer flow | Browse, view and cart interaction events, simulated order placement, customer order history |
| Sales intelligence | GMV, order count, AOV, trends, top products, vendor leaderboard, low-stock counts |
| Inventory intelligence (M2) | Stock status, warehouses, category hierarchy, inventory turnover, weekly Random Forest demand forecast, low-stock alerts, safety-stock reorder plan, stock movement ledger |
| Customer analytics (M2) | Spend, AOV, repeat rate, top customers, view→cart→buy funnel, K-Means RFM segments with silhouette and stability |
| Recommendations (M2) | Hybrid item-based collaborative filtering with reasons, impression/click tracking, CTR, offline HitRate/Precision/Recall |
| Demand (M1) | 7-day moving-average baseline (`/api/analytics/forecast`, kept for compatibility) |
| Revenue analytics (M3) | GMV, growth (30-day, month on month), category mix, Pareto concentration, acquisition cohorts, vendor benchmarking with ranks and percentiles |
| Customer intelligence (M3) | Churn-risk model (logistic regression, time-based test), 12-month customer value, segment-level product picks |
| MLOps (M3) | MLflow tracking and model registry with champion/challenger promotion; API serves the production forecast model |
| Automated workflows (M3) | APScheduler jobs with run history and retries: retraining, analytics refresh, data-quality checks, daily reports |
| BI dashboards (M3) | Admin, vendor and customer dashboards with live KPIs (5 s refresh), models & workflows page, results page |
| Reporting | Vendor-scoped CSV and PDF overview (M1); Excel and PDF business reports with charts (M3) |
| Delivery | PostgreSQL + Alembic, Docker Compose, GitHub Actions tests/build, optional Render hooks |

**Not yet included:** payment gateway, returns/refunds, real supplier/warehouse feeds, privacy consent workflows, production rate-limiting, external ETL from source systems. These are later milestones; don't describe them as completed.

## Milestone 2: inventory intelligence and customer analytics

```bash
pip install -r requirements-dev.txt -r requirements-dashboard.txt
alembic upgrade head                      # adds warehouses, categories, lead time, unit cost
python -m scripts.seed_milestone2         # 2 years of synthetic orders (dev only, ~30 s)
python -m scripts.evaluate_milestone2     # writes reports/MILESTONE2_EVALUATION.md
python -m scripts.evaluate_milestone2 --olist   # optional: also validate on real Olist data
```

With Docker: `make seed-m2` after `make up`. Demo logins printed by the seeder: `demo.admin@example.com / DemoAdmin123!`, `vendor1@shopsense.example / DemoVendor123!`, `shopper1@shopsense.example / DemoShopper123!`.

| Target (brief) | Measured | Met | How |
| --- | --- | --- | --- |
| Forecast accuracy ≥ 80% | 84.2% | Yes | 1 − WAPE, weekly per category, last 12 weeks held out |
| Clustering quality ≥ 0.85 | 0.34 silhouette | **No** | K-Means k=3 on log RFM; bootstrap stability 0.88 |
| Recommendation relevance ≥ 75% | 75.1% | Yes | HitRate@10 on purchases in the last 60 days (popularity baseline 51.3%) |

Product-level forecasts reach about 69%, the same as a 4-week average, because single products sell a few units a week. On real Olist data, category forecasts reach 75.5% and the model loses to a naive forecast for the store total. See [the Milestone 2 guide](docs/MILESTONE2_GUIDE.md) for methods, formulas and limitations.

## Milestone 3: advanced analytics, APIs and reporting

```bash
pip install -r requirements-dev.txt -r requirements-dashboard.txt
alembic upgrade head                        # adds workflow_runs and analytics_snapshots
python -m scripts.seed_milestone2           # demo data, if not loaded yet
python -m app.scheduler --run all           # train + register models, refresh analytics, write reports
python -m app.scheduler                     # keep running workflows on their schedule
mlflow ui --backend-store-uri sqlite:///mlflow.db   # model registry at http://localhost:5000
python -m scripts.evaluate_milestone3       # with the API running: load, consistency and workflow tests
```

With Docker, `docker compose up --build` also starts the `scheduler` and `mlflow` services.

| Target (plan) | Measured | Met | How |
| --- | --- | --- | --- |
| API p95 ≤ 300 ms under load | 169 ms | Yes | 25 users + 1 order/s for 60 s, 1,201 requests, 0 errors; 19 of 19 endpoints under 300 ms |
| Dashboard consistency ≥ 99% | 100% | Yes | 193 of 193 live reads equal a direct database count while orders arrive |
| Workflow success 100% | 100% | Yes | 36 of 36 scheduled runs across 6 jobs |

Measured on one shared CPU core with SQLite and 17,800 synthetic orders. Load sweep p95: 10 users 88 ms, 25 users 169 ms, 50 users 244 ms. Heavier analytics panels refresh in the background at most every 30 s (60 s since Milestone 4) and show how many orders behind they are; live KPIs are always exact. See [the Milestone 3 guide](docs/MILESTONE3_GUIDE.md) and [the evaluation report](reports/MILESTONE3_EVALUATION.md).

## Milestone 4: optimization, testing and finalization

```bash
alembic upgrade head                                   # adds uat_responses
python -m scripts.generate_large_dataset               # 106,844 synthetic transactions in data/large (~40 s)
python -m scripts.seed_milestone2 --data data/large    # load them into the database you point DATABASE_URL at
python -m app.scheduler --run all                      # seven workflows, including the new monitor_models
python -m pytest                                       # unit, integration, regression and documentation tests
python -m scripts.evaluate_milestone4 --stages scale   # time every pipeline on 100,000+ transactions
python -m scripts.evaluate_milestone4 --stages load --users 100,250,500   # with the API running (Locust)
python -m scripts.validate_docs                        # 16 documentation checks
```

New in the app: **Executive dashboard** (admin and vendor, with a one-page PDF), **System status** (every component checked live, model monitoring, application log), **Acceptance testing** (tasks and questionnaire for every role; admins see the score). The results pages are now named after what each milestone delivered: *Inventory Intelligence & Customer Analytics* (M2), *Advanced Analytics, APIs & Reporting* (M3) and *Optimization, Testing & Finalization* (M4).

| Criterion (plan) | Measured | Met | How |
| --- | --- | --- | --- |
| Analytics at 100,000+ transactions within operational limits | 106,844 transactions | Yes | 19 pipelines and workflows timed cold, all within their limits; peak memory 848 MB (limit 2 GB); 7 of 7 totals match the source data to the cent |
| API p95 under load | 180 ms at 100 users, 265 ms at 250 users | Yes, up to 250 users | Locust, steady state, 0 errors |
| Load test at 500 users (plan step) | p95 2.6 s, 0 errors, 70 requests/s | No (latency) | CPU-bound: API, SQLite and Locust shared one 2-core machine; size up for 500 users (see the deployment guide) |
| UAT satisfaction ≥ 85% (admins and vendors) | Collecting responses | Not yet | Needs at least 10 real admin and vendor responses in **Acceptance testing**; nothing is filled in by hand |
| Documentation complete and validated | 16 of 16 checks | Yes | `scripts/validate_docs.py`, also run by the test suite and CI |

Deployment: `deployment/docker-compose.prod.yml` (one server) or `render.yaml` (Render blueprint); see [the deployment guide](docs/DEPLOYMENT_GUIDE.md). Full method, the five load-test problems found and fixed, and viva notes: [the Milestone 4 guide](docs/MILESTONE4_GUIDE.md). Measured report: [reports/MILESTONE4_EVALUATION.md](reports/MILESTONE4_EVALUATION.md).

## Project documentation and mentor guide

- **[Milestone 4 Guide](docs/MILESTONE4_GUIDE.md)** — executive KPIs, system status, model monitoring, 100k-transaction scale test, load tests, UAT, deployment, documentation set and viva notes.
- Operating the platform: [Architecture](docs/ARCHITECTURE.md), [Deployment guide](docs/DEPLOYMENT_GUIDE.md), [Operations manual](docs/OPERATIONS_MANUAL.md), [Admin guide](docs/ADMIN_GUIDE.md), [Model reference](docs/MODEL_REFERENCE.md), [API documentation](docs/API_DOCUMENTATION.md), [UAT plan](docs/UAT_PLAN.md).

- **[Milestone 3 Guide](docs/MILESTONE3_GUIDE.md)** — API services, revenue analysis, MLflow registry, workflows, BI dashboards, evaluation method and viva notes.

- **[Milestone 2 Guide](docs/MILESTONE2_GUIDE.md)** — inventory forecasting, alerts, replenishment, segmentation and recommendation design, evaluation protocol and viva notes.

- **[End-to-End Mentor Implementation Guide](docs/MENTOR_IMPLEMENTATION_GUIDE.md)** — code walkthrough for vendor management, live analytics, Olist historical analytics, API examples, test coverage, and a timed demo script.
- [Project Documentation & Mentor Guide](docs/PROJECT_GUIDE.md) — Steps 1–20 audit, repository/file guide, database design, implementation gaps, and viva preparation.
- [Olist Dataset Methodology](docs/OLIST_DATASET.md) — dataset provenance, licensing, joins, metric definitions, and reproducibility.
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) — local, one-server Docker Compose and Render deployment, environment variables, smoke test, backups and rollback.

## Folder structure

```text
ShopSense/
├── app/
│   ├── main.py, config.py, database.py, models.py, schemas.py, security.py
│   ├── inventory/       inventory_tracking.py inventory_forecasting.py stock_alert.py   (M2)
│   ├── customer/        analytics.py segmentation.py                                    (M2)
│   ├── recommendation/  recommendation.py                                               (M2)
│   ├── routers/  auth vendors products orders behavior analytics
│   │             inventory catalog customer_analytics recommendations                   (M2)
│   ├── api/                    revenue, forecast, customer, recommendation, ops routes  (M3)
│   ├── analytics/              revenue_analysis.py snapshots.py refresher.py           (M3)
│   ├── forecasting/            service.py (serves the MLflow production model)         (M3)
│   ├── customer_intelligence/  churn.py (churn risk + 12-month value)                  (M3)
│   ├── recommendations/        segment_recommendations.py                              (M3)
│   ├── mlflow_tracking/        tracking.py models.py                                   (M3)
│   ├── scheduler/              jobs.py runner.py __main__.py (APScheduler)             (M3)
│   ├── reports/                excel_reports.py pdf_reports.py data.py                (M3)
│   └── services/ analytics.py intelligence.py bi.py
├── data/      synthetic Milestone 2 CSVs (generate_milestone2_data.py, seed 42)
├── reports/   MILESTONE2/3_EVALUATION.md + .json; generated/ (scheduled Excel/PDF, not committed)
├── dashboard/ dashboard.py ui.py pages/ (Historical, Inventory, Customers, Recommendations, Milestone 2,
│              Admin/Vendor/Customer dashboards, Models & workflows, Milestone 3)
├── scripts/bootstrap_admin.py, seed_demo.py
├── alembic/versions/0001_initial.py
├── tests/  conftest.py test_api.py
├── docs/ DEPLOYMENT.md ROADMAP.md
├── .github/workflows/ ci.yml deploy-render.yml
├── Dockerfile.api, Dockerfile.dashboard, docker-compose.yml
├── requirements*.txt, .env.example, Makefile
└── README.md
```

## Authorization model

- **Admin:** approve/suspend vendors; all-vendor overview, rankings, exports and product inventory administration.
- **Vendor:** only see **their own** products, stock and sales; must be approved to create/update listings.
- **Customer:** browse, purchase simulated items, record their own interactions, and access their own order history/recommendations.

A single checkout can include multiple vendors; vendor order views return only that vendor's line items and vendor-only subtotal. Customer and admin orders show the complete order.

## API overview

Open `http://localhost:8000/docs` for request and response schemas.

| Method | Endpoint | Permission |
| --- | --- | --- |
| POST | `/api/auth/register/vendor` | Public |
| POST | `/api/auth/register/customer` | Public |
| POST | `/api/auth/login` | Public |
| GET | `/api/auth/me` | Authenticated |
| GET | `/api/vendors` | Admin |
| PATCH | `/api/vendors/{id}/status?status=approved` | Admin |
| GET | `/api/vendors/me` | Vendor |
| GET | `/api/products` | Public |
| POST | `/api/products` | Approved vendor |
| PATCH | `/api/products/{id}` | Owner vendor or admin |
| PUT | `/api/products/{id}/inventory` | Owner vendor or admin |
| POST | `/api/orders` | Customer |
| GET | `/api/orders` | Own orders; vendor-scoped; or all (admin) |
| POST | `/api/customers/interactions` | Customer |
| GET | `/api/customers/recommendations/me` | Customer |
| GET | `/api/analytics/summary` | Vendor/admin |
| GET | `/api/analytics/trends` | Vendor/admin |
| GET | `/api/analytics/top-products` | Vendor/admin |
| GET | `/api/analytics/forecast?product_id=1` | Vendor/admin |
| GET | `/api/analytics/vendors` | Admin |
| GET | `/api/analytics/customer-segments` | Vendor/admin |
| GET | `/api/analytics/sales.csv` | Vendor/admin |
| GET | `/api/analytics/sales.pdf` | Vendor/admin |
| GET | `/api/inventory/overview`, `/status`, `/alerts` | Vendor (own) / admin |
| GET | `/api/inventory/replenishment?service_level=0.95&review_days=7` | Vendor (own) / admin |
| GET | `/api/inventory/turnover?days=90` | Vendor (own) / admin |
| GET | `/api/inventory/forecast/{product_id}?weeks=4` | Owner vendor / admin |
| GET | `/api/inventory/movements/{product_id}` | Owner vendor / admin |
| GET / POST | `/api/warehouses` | Vendor+admin / admin |
| GET / POST | `/api/categories` | Public / admin |
| GET | `/api/customer-analytics/overview` | Vendor (own) / admin |
| GET | `/api/customer-analytics/segments?k=3&auto_k=false` | Vendor (own) / admin |
| GET | `/api/recommendations/me?limit=8` | Customer |
| POST | `/api/recommendations/feedback` | Customer |
| GET | `/api/recommendations/metrics` | Admin |
| GET | `/api/evaluation/milestone2` | Vendor/admin |
| GET | `/api/live/kpis`, `/api/live/version` | Vendor (own) / admin |
| GET | `/api/revenue/overview`, `/cohorts`, `/benchmark` | Vendor (own, anonymous peers) / admin |
| GET | `/api/analytics/revenue`, `/vendor-performance`, `/customers` | Vendor (own) / admin |
| GET | `/api/customer-intelligence/overview`, `/at-risk` | Vendor (own) / admin |
| GET | `/api/recommendations/segments` | Vendor (own) / admin |
| GET | `/api/recommend/{customer_id}` | Admin |
| GET | `/api/forecast/summary`, `/api/forecast/{product_id}` | Vendor (own) / admin |
| GET | `/api/forecast/model`, `/api/mlops/models`, `/api/mlops/runs` | Admin |
| GET / POST | `/api/workflows`, `/api/workflows/runs`, `/api/workflows/{job}/run` | Admin |
| GET | `/api/reports/business.xlsx`, `/api/reports/business.pdf` | Vendor (own) / admin |
| GET | `/api/evaluation/milestone3` | Vendor / admin |
| GET | `/health`, `/ready` | Public |

## Deploy to GitHub and hosting

See [**Deployment guide**](docs/DEPLOYMENT.md) for GitHub repository creation, branch workflow, Render + managed PostgreSQL steps, secrets, deployment hooks, verification and rollback. See [**Implementation roadmap**](docs/ROADMAP.md) for the original 1–2 week foundation milestone and all subsequent ML/ETL modules.

## Security checklist

- Use unique strong `JWT_SECRET`, `ADMIN_PASSWORD`, and DB credentials in **environment secrets** (never commit `.env`).
- Always run HTTPS behind a trusted host. Turn off demo seeding and sample accounts for production.
- Run database migrations and keep reliable backups; configure alerts, audit logging and rate limiting before real customers.
- Define currency/tax handling, compliant payment provider and order lifecycle before accepting money.
- Do not store payment-card numbers or sensitive credentials in ShopSense.
- Benchmark heavy analytics queries and add indexes/aggregated tables as data volume grows.

## Vendor products not showing to customers?

A vendor being approved is **not** the same thing as publishing a product. Try this flow:

1. Sign in as **Admin** and approve the vendor in the **Vendors** tab.
2. Sign out, sign in as that **Vendor**, and open **My products**.
3. Add at least one product. Its **Customer visibility** column should read `True`.
4. If the product is hidden, use **Show or hide a product** to activate it.
5. Sign in as a **Customer**, and open **Product catalog**. The product should appear.

Active products from approved shops are shown even when stock is zero, but the Add to cart button is disabled. For quick debugging, open `GET /api/products` in `/docs`; no login is needed for that endpoint. If this endpoint returns the product but the dashboard doesn't, make sure the dashboard `API_URL` points to the same backend/database as the vendor dashboard. The status shown on **My products** explains why an item is hidden.

## Solo project deadline (16 October 2026)

- **12 Oct:** Upload repository, verify local setup, fix customer catalog visibility.
- **13 Oct:** Manually demo vendor approval, product creation, orders and stock changes.
- **14 Oct:** Add screenshots, verify sales charts and write test results.
- **15 Oct:** Deploy the API, database and dashboard; check live URLs and secrets.
- **16 Oct:** Final demo, README cleanup and submission.

This is an educational MVP with explainable rules. I am keeping the ML forecast as a baseline rather than presenting it as a trained model. See [Roadmap](docs/ROADMAP.md) for stretch goals.

## Historical real-data analytics (Olist)

ShopSense now includes a **separate historical analytics page** powered by the Brazilian E-Commerce Public Dataset by Olist (about 100k anonymized orders from 2016–2018). Open **Historical Analytics** in the Streamlit sidebar to see actual seller/product performance, monthly delivered-item sales, category comparisons, state filters, and CSV ranking exports. The first launch downloads five original CSVs from a public mirror; it may take a little time.

Historical prices are denominated in **Brazilian reais (R$)**; `item sales value` sums delivered-item `price` and is **not profit, payments or net revenue**. Olist's anonymous seller IDs are **not** users registered in the 2026 live marketplace. The historical page never modifies the marketplace PostgreSQL tables.

To reproduce the analysis locally after installing `requirements-dashboard.txt`:

```bash
python -m scripts.analyze_olist --download
pytest -q tests/test_historical_data.py
```

**Source, data dictionary, quality checks, alternate official Kaggle download, license CC BY-NC-SA 4.0 and metric definitions:** [Olist dataset methodology](docs/OLIST_DATASET.md).
