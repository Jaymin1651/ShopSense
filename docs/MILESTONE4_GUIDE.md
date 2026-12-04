# Milestone 4 guide: optimization, testing and finalization

Milestone 4 (weeks 7–8) turns ShopSense into a finished, deployable platform: production configuration, an executive reporting module, system status and model monitoring, testing at 100,000+ transactions, user acceptance testing, deployment packages and a complete, validated documentation set. Version **1.0.0**.

## 1. Plan to code

| Plan step | Where it lives |
| --- | --- |
| 1 Production configuration | `app/config.py` (`PROJECT_NAME`, `VERSION = '1.0.0'`, `MAX_RECORDS`, log settings) |
| 2 API optimization | `app/main.py` (title "ShopSense Analytics Platform", version, request logging, timing); connection pool in `app/database.py` |
| 3 Integration status module | `GET /api/system-status` (`app/monitoring/system_status.py`), dashboard **System status** |
| 4 100,000-transaction test data | `scripts/generate_large_dataset.py` → `data/large/` (106,844 transactions) |
| 5 Performance optimization | vectorised KPIs in `app/services/executive.py`; throttled background refresh; scale test |
| 6 Executive KPI API | `GET /api/executive` |
| 7 Executive BI dashboard | `dashboard/pages/11_Executive_Dashboard.py` + one-page PDF (`app/reports/executive_report.py`) |
| 8 Advanced business intelligence | vendor performance, category growth, risks, revenue + forecast value on the executive dashboard |
| 9 Integration testing | `tests/test_milestone4.py::test_end_to_end_marketplace_journey` and the API tests |
| 10 Regression testing | `tests/test_regression.py` (forecast, recommender, churn, segmentation quality locked in) |
| 11 Load testing | `locustfile.py` (Locust), run by `scripts/evaluate_milestone4.py --stages load` |
| 12 User acceptance testing | `app/uat/`, `POST /api/uat/feedback`, dashboard **Acceptance testing**, `docs/UAT_PLAN.md` |
| 13 Analytical validation | `app/monitoring/model_monitor.py` (MAE, accuracy vs baseline) |
| 14 Model monitoring | `monitor()` rules + scheduled job `monitor_models` (retrains when needed) |
| 15 Logging framework | `app/monitoring/logger.py` → `logs/shopsense.log`, `logs/access.log` |
| 16 Docker deployment | `Dockerfile.api`, `Dockerfile.dashboard`, `deployment/docker-compose.prod.yml`, `render.yaml` |
| 17 API documentation | `docs/API_DOCUMENTATION.md`, generated from the code by `scripts/build_api_docs.py` |
| 18 Architecture documentation | `docs/ARCHITECTURE.md` |
| 19 Deployment guide | `docs/DEPLOYMENT_GUIDE.md` |
| 20 Operational manual | `docs/OPERATIONS_MANUAL.md` |
| (criterion 3) model references, admin docs | `docs/MODEL_REFERENCE.md`, `docs/ADMIN_GUIDE.md`; validated by `scripts/validate_docs.py` |

The plan's folders (`backend/api`, `backend/monitoring`, …) are mapped to ShopSense's `app/` package in `docs/ARCHITECTURE.md`; the package keeps its name because every import, migration and Dockerfile since Milestone 1 uses it.

## 2. Where the build differs from the plan's sample code, and why

| Plan sample | Built instead | Why |
| --- | --- | --- |
| `/system-status` returns fixed "OK" strings | Each component is checked live (database query, registry aliases, model loaded, workflow history, snapshot lag, dashboard health, docs present) | A hard-coded status cannot detect a failure |
| 100,000 rows of independent random numbers | The Milestone 2 simulation with 4,300 customers: seasons, trend, baskets, browsing | Models cannot learn from noise, so random data cannot test the analytics |
| Executive KPIs read a CSV on every request | SQL and vectorised pandas over the live database, served through snapshots | Always current, and fast |
| UAT report types in 89%, 91%, 88% | A real questionnaire in the app; satisfaction computed from answers; "Collecting responses" until 10+ admins and vendors have answered | A typed-in result is not a test |
| `MAE = 221.43`, retrain if `mae > 300` | MAE measured on the last 8 weeks, compared with a 4-week-average baseline; Healthy / Watch / Retraining required | A fixed MAE means different things for small and large shops |
| `print(log)`-style logging | Rotating key=value logs, a request log, slow-request and server-error events | Operators need history and search |
| Dockerfile `COPY . .`, runs as root | Non-root user, health checks, migrations at start, production compose with restart policies | Production safety |

## 3. Results

Measured by `python -m scripts.evaluate_milestone4`; the full tables are in `reports/MILESTONE4_EVALUATION.md` and on the **Optimization, Testing & Finalization** page.

| Criterion | Target | Measured | Met? |
| --- | --- | --- | --- |
| Analytics at 100,000+ transactions within operational limits | 100,000+ transactions | 106,844 transactions (53,708 orders, 4,166 customers) | Yes |
| Load test at 500 concurrent users | p95 ≤ 300 ms, errors < 1% | p95 2.6 s, 0 errors | No (latency) |
| User acceptance satisfaction (admins and vendors) | ≥ 85% | Collecting responses | Not yet |
| Documentation complete and validated | All checks pass | 16 of 16 | Yes |

**Scale.** 19 pipelines and workflows were timed cold on 106,844 transactions, each against a limit written down before the test. All were within their limits; the slowest page-level computation was the executive KPIs (14 s cold, limit 30 s, then served from a snapshot in milliseconds), the slowest workflow `refresh_snapshots` (36 s, limit 10 minutes). Peak memory was 848 MB (limit 2 GB). Seven correctness checks compare the analytics with SQL and with the source file: revenue 16,363,487.39 and 53,708 orders everywhere, and every one of the 4,166 customers segmented.

**Load.** Locust, three user types (admins, vendors, shoppers who place orders), 3-10 s pauses, 25 new users per second, two minutes of steady state per level, exact percentiles from every request:

| Users | Requests/s | Analytics p50 | Analytics p95 | Errors |
| --- | --- | --- | --- | --- |
| 100 | 16 | 28 ms | 180 ms | 0% |
| 250 | 40 | 33 ms | 265 ms | 0% |
| 500 | 70 | 210 ms | 2.6 s | 0% |

The 300 ms target holds up to 250 users. At 500 users nothing failed, but requests queued for CPU (see section 4).

**Model monitoring.** On the demo data the forecast's MAE over the last 8 weeks is 10.72 units against 11.18 for the simple baseline, accuracy 82.6%, so the status is Healthy.

**UAT.** The questionnaire is live in the app, but satisfaction is only reported once real people have answered (section 5). No response has been invented.

## 4. Performance work

The load tests found five real problems. Each was diagnosed from the API log and fixed in code, then the test was run again.

| # | What the test showed | Cause | Fix |
| --- | --- | --- | --- |
| 1 | 100 users: p95 78 s, 2% errors, 320 "QueuePool limit … timed out" errors | Every new order made each API worker retrain its models in the background on all CPU cores; requests waited for CPU while holding a database connection, and the 15-connection pool ran out | Pool 20 + 20 that fails after 10 s; in-API model rebuilds at most every 15 minutes (`SHOPSENSE_MODEL_REFRESH_SECONDS`, the scheduler still retrains nightly); in-API training on one thread (`n_jobs=1`) |
| 2 | 500 users: 30% errors, sign-in took 114 s | 500 sign-ins in 20 s, each a deliberately slow 480,000-round password hash, held database connections and every worker thread | The sign-in releases its connection before the hash; hashes run on their own limited threads (at most half the cores), so they queue without blocking analytics; the background refresher runs at low priority and refreshes each result at most once a minute, checking first whether another worker already did |
| 3 | 500 users: still 1,098 pool time-outs | FastAPI closed each request's database session on a worker thread; with every thread busy waiting for a connection, the sessions that would free connections could not close. Also, the sign-in check held its connection while the request waited for a thread | Session clean-up runs on the event loop (`async def get_db`); the user lookup hands its connection back at once |
| 4 | 500 users: 0.6% "connection reset by peer", no server error | Uvicorn closes idle connections after 5 s; Locust users pause 3-10 s, so a request sometimes reused a connection the server was closing | `--timeout-keep-alive 75` (`KEEP_ALIVE_SECONDS`), longer than typical load-balancer idle time-outs |
| 5 | Reported p95 looked worse than reality | The first estimate combined per-endpoint percentiles crudely | Every response time is recorded and the exact percentile is computed |

After the fixes, errors fell to 0% at every level. What is left at 500 users is plain CPU saturation: the API used about 180% of the 200% available, on a machine it shared with the database and with Locust itself. Each request costs about 25 ms of CPU on average, so 500 users (70 requests/s) keep almost two cores busy. Giving the API about 4 vCPU and moving the database to its own server should bring p95 under 300 ms; that is an estimate, and the deployment guide explains how to re-run the test on the real server.

## 5. User acceptance testing

Follow `docs/UAT_PLAN.md`. Testers sign in, open **Acceptance testing**, try the tasks for their role, and answer seven 1–5 questions. Satisfaction = the share of admins and vendors who rate overall satisfaction 4 or 5. The result is only valid with at least 10 admin + vendor responses, including 3 of each; until then the status is "Collecting responses". Answers collected on paper or in an online form are imported with `python -m scripts.uat_import FILE.csv`. Re-run `python -m scripts.evaluate_milestone4 --stages uat` to update the report.

## 6. Deployment

* **Local:** README Quick start.
* **One server (production):** `deployment/docker-compose.prod.yml` (PostgreSQL, API with 2 workers, scheduler, MLflow UI, dashboard; restart automatically; ports only on localhost behind a TLS proxy).
* **Render:** `render.yaml` blueprint (database, API with the scheduler inside, dashboard).
* **After every deploy:** `python -m deployment.smoke_test --api … --email … --password …`.
* **CI:** GitHub Actions runs migrations, all tests (including documentation validation), the API-reference check, and builds both Docker images on every push.

## 7. Viva notes

* **Why is the UAT not passed yet?** Satisfaction must come from real administrators and vendors. The questionnaire, scoring and report are built and tested; the score appears as soon as at least ten people have answered. Inventing numbers would make the result meaningless.
* **What are "operational performance limits"?** Written down before testing (`LIMITS` in `scripts/evaluate_milestone4.py`): page-load analytics within seconds, background workflows well inside their schedule, peak memory under 2 GB, and the API's 300 ms p95 target from Milestone 3 under load.
* **How do you know the 100k analytics are correct?** Seven checks: rows loaded, revenue from SQL, pandas and the source file, order count, every customer segmented; all equal to the cent.
* **What happens if a model gets worse?** `monitor_models` measures it daily; "Retraining required" triggers a retrain at once, and the registry only promotes a new version if it scores at least as well.
* **What was the hardest bug?** The 500-user pool exhaustion (problem 3 in section 4). Every request was fast on its own; under load, FastAPI's session clean-up needed a worker thread, and all threads were busy waiting for connections that only that clean-up would free. Moving the clean-up to the event loop removed all 1,098 time-outs.
* **Why not claim 500 users passed?** Because p95 was 2.6 s. The test shows the cause (CPU, not errors or code faults) and the fix (more cores), and the report says "No".
* **Known limits:** load tests ran the API, the database and Locust on one 2-core machine with SQLite; Docker images could not be built in the development sandbox (Docker Hub blocked) and are built by GitHub Actions; UAT needs real participants.
