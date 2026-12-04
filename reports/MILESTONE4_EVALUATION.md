# Milestone 4 evaluation: optimization, testing and finalization

Generated 2026-12-04 11:06 UTC by `python -m scripts.evaluate_milestone4`. Every figure is measured.

| Criterion | Target | Measured | Met? |
| --- | --- | --- | --- |
| Analytics at 100,000+ transactions within operational limits | 100,000+ transactions | 106,844 | Yes |
| Load test at 500 concurrent users | p95 <= 300 ms, errors < 1% | 2.6 s | No |
| User acceptance satisfaction (admins and vendors) | >= 85% | pending | Pending |
| Documentation complete and validated | All checks pass | 16/16 | Yes |

## Notes

- **Analytics at 100,000+ transactions within operational limits.** 19 pipeline stages timed cold on 106,844 transactions (53,708 orders, 4,166 customers): all within their limits; peak memory 848 MB (limit 2048 MB). 7 of 7 correctness checks passed. Load test, highest level (500 users): 69.8 requests/s, analytics p95 2634 ms, errors 0.0%. Levels within 300 ms: 100 users, 250 users.
- **Load test at 500 concurrent users.** Errors 0.0%. 7,049 requests at 69.8 requests/s; median 210.4 ms, p95 2634 ms, p99 4098.9 ms; API CPU 181.2% of 200% available, with Locust running on the same machine. Sign-in p95 31077.3 ms (480,000-round password hashing is slow on purpose).
- **User acceptance satisfaction (admins and vendors).** Collecting responses: 0 responses (0 admins, 0 vendors). 
- **Documentation complete and validated.** 8 documents. No problems found.

## Pipelines on 106,844 transactions (2 CPU cores, sqlite)

| Stage | Seconds | Limit | Within? |
| --- | --- | --- | --- |
| Load all transactions from the database | 0.763 | 15 | Yes |
| Live KPIs (SQL, one request) | 0.051 | 0.3 | Yes |
| Executive KPIs | 14.24 | 30 | Yes |
| Revenue analysis | 0.838 | 30 | Yes |
| Customer cohorts | 0.837 | 30 | Yes |
| Vendor benchmarking | 0.715 | 30 | Yes |
| Customer segmentation (K-Means) | 1.267 | 60 | Yes |
| Churn model: train and score | 3.076 | 120 | Yes |
| Recommender: fit | 0.171 | 120 | Yes |
| Demand forecaster: train | 1.329 | 300 | Yes |
| Demand forecast: all products, 12 weeks | 2.904 | 120 | Yes |
| Inventory: status, alerts, reorder plan | 4.448 | 60 | Yes |
| Model health monitoring | 0.401 | 120 | Yes |
| Workflow refresh_snapshots (every scope) | 35.5 | 600 | Yes |
| Workflow retrain_forecast (MLflow) | 8.96 | 900 | Yes |
| Workflow retrain_churn (MLflow) | 4.49 | 600 | Yes |
| Workflow evaluate_models | 34.27 | 900 | Yes |
| Workflow scheduled_reports | 9.01 | 120 | Yes |
| Workflow data_quality | 0.11 | 60 | Yes |

## Correctness at scale

| Check | Expected | Actual | Passed |
| --- | --- | --- | --- |
| Transactions loaded = transactions in the database | 106,844 | 106,844 | Yes |
| Live KPI revenue = SQL sum | 16,363,487.39 | 16,363,487.39 | Yes |
| Pandas revenue = SQL sum | 16,363,487.39 | 16,363,487.39 | Yes |
| Live KPI orders = SQL count | 53,708 | 53,708 | Yes |
| Every customer segmented | 4,166 | 4,166 | Yes |
| Transactions = source file rows | 106,844 | 106,844 | Yes |
| Revenue = source file total | 16,363,487.39 | 16,363,487.39 | Yes |

## Load tests (Locust)

| Users | Requests | Req/s | Analytics p50 ms | Analytics p95 ms | Analytics p99 ms | Sign-in p95 ms | Errors % | API CPU avg % | API memory peak MB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100 | 1,905 | 16.3 | 27.6 | 179.6 | 392.8 | 4849.0 | 0.0 | 90.4 | 1526.4 |
| 250 | 4,395 | 39.6 | 32.9 | 264.5 | 605.1 | 8836.4 | 0.0 | 130.6 | 1768.6 |
| 500 | 7,049 | 69.8 | 210.4 | 2634.5 | 4098.9 | 31077.3 | 0.0 | 181.2 | 1881.0 |

Percentiles are exact, computed from every steady-state request (statistics reset once all users have started). The API (2 workers), SQLite and Locust shared one 2-core machine.

Endpoints at 500 users:

| Endpoint | Requests | p50 | p95 | p99 | Failures |
| --- | --- | --- | --- | --- | --- |
| `POST /api/auth/login` | 254 | 17000.0 | 32000.0 | 35000.0 | 0 |
| `/api/system-status` | 193 | 780.0 | 4100.0 | 5800.0 | 0 |
| `/api/inventory/alerts` | 84 | 310.0 | 3300.0 | 4665.0 | 0 |
| `/api/recommendations/me` | 1205 | 350.0 | 3300.0 | 4700.0 | 0 |
| `POST /api/orders` | 216 | 170.0 | 3000.0 | 5100.0 | 0 |
| `/api/inventory/replenishment` | 354 | 330.0 | 2800.0 | 4500.0 | 0 |
| `/api/orders` | 478 | 160.0 | 2800.0 | 4300.0 | 0 |
| `/api/forecast/{product_id}` | 357 | 220.0 | 2700.0 | 3900.0 | 0 |
| `/api/inventory/status` | 377 | 290.0 | 2700.0 | 3800.0 | 0 |
| `/api/revenue/benchmark` | 429 | 160.0 | 2700.0 | 4100.0 | 0 |
| `/api/live/kpis` | 1028 | 310.0 | 2600.0 | 4000.0 | 0 |
| `/api/revenue/overview` | 157 | 120.0 | 2500.0 | 4200.0 | 0 |
| `/api/customer-intelligence/overview` | 76 | 150.0 | 2400.0 | 3500.0 | 0 |
| `/api/executive` | 833 | 170.0 | 2400.0 | 3700.0 | 0 |
| `/api/products/mine` | 103 | 46.0 | 2100.0 | 2900.0 | 0 |
| `/api/products` | 825 | 110.0 | 2000.0 | 2900.0 | 0 |
| `/api/monitoring/models` | 80 | 150.0 | 1700.0 | 3560.0 | 0 |

## User acceptance testing

Status: **Collecting responses**. 


## Documentation validation

- PASS: README.md is complete
- PASS: docs/API_DOCUMENTATION.md is complete
- PASS: docs/ARCHITECTURE.md is complete
- PASS: docs/DEPLOYMENT_GUIDE.md is complete
- PASS: docs/OPERATIONS_MANUAL.md is complete
- PASS: docs/MODEL_REFERENCE.md is complete
- PASS: docs/ADMIN_GUIDE.md is complete
- PASS: docs/UAT_PLAN.md is complete
- PASS: API reference matches the code
- PASS: Every API endpoint is documented
- PASS: Every link in the documentation resolves
- PASS: Every python -m command exists
- PASS: Every environment variable is in the deployment guide
- PASS: Every workflow is in the operations manual
- PASS: Every model and metric is in the model reference
- PASS: Every dashboard page is in the admin guide
