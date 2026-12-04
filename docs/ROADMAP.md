# ShopSense development roadmap and source-to-implementation map

Based on the uploaded **"concept 8 oct 26"** (ShopSense Multi-Vendor E-Commerce Analytics Platform), especially its sections **Outcomes**, **Modules to be Implemented**, and **Milestone 1 (Weeks 1–2)**. The document specifies Milestone 1 at Week 2 with a vendor registration correctness target of at least **99%**, transaction consistency **98%**, and successful marketplace visualizations. Those are **targets**, not measured achievements in this starter.

## Actual vs planned scope

| Source module | Implemented MVP | Remaining work |
| --- | --- | --- |
| 1. Vendor Management & Marketplace Onboarding | Vendor registration, pending review, admin approval/rejection/suspension, JWT roles | Government/business compliance checks, vendor commission settlement, contact verification |
| 2. Product & Inventory Analytics | Products, stock updates, audit movements, low-stock counts, moving-average baseline | Supplier feeds, warehouse modeling, trained seasonal replenishment forecasting, alert delivery |
| 3. Sales & Revenue Intelligence | Order records, snapshots, GMV, AOV, top products, trends, admin/vendor scope | Payments, refunds, discounts, taxes, fees, net revenue and profit margins, true realtime streaming |
| 4. Customer Behavior & Recommendation | Interaction logging, category-affinity suggestions, rule-based recency/frequency segments | Collaborative filtering, clustering, predictive churn, retention experiments |
| 5. Data Management & Analytics Infrastructure | PostgreSQL/SQLAlchemy, Alembic, seed records | Scheduled ETL from outside systems, data-validation jobs, MLflow registry and data contracts |
| 6. API, Reporting & CI Integration | FastAPI REST, CSV and PDF, Docker, tests, GitHub Actions CI, optional CD hooks | Scheduled reports/email, distributed job runner, production release verification |
| 7. Optional BI Dashboard | Streamlit sales/stock/vendor/segment dashboard | Advanced side-by-side vendor benchmarking, cohort conversion and CLV analytics |

## Milestone 1: Weeks 1–2 — foundation

1. **Repository & infrastructure:** main + a stable main branch, CI, PostgreSQL, migrations and Docker startup.
2. **Vendor onboarding:** register a vendor, enter `pending`, admin approves or rejects, login blocked from new listings until approval.
3. **Catalog/inventory:** vendor creates priced products and manages stock; only approved vendor listings are public.
4. **Sales baseline:** record demo checkout and aggregate consistent GMV, product and vendor metrics.
5. **Demo:** admin registers/approves, vendor lists products, customer orders, dashboard reflects stock and GMV.

**Evaluation:** verify at least 100 registration cases with valid, invalid and duplicate payloads; compute `successful_expected_outcomes / test_cases` for the 99% benchmark. Reconcile per-order item line sums with all-vendor GMV under refund-free seed data and compute transactional consistency relative to a reference SQL query for the 98% target. A few passing functional tests do *not* prove these percentage targets.

## Milestone 2: Weeks 3–4 — inventory intelligence & customer analytics (done)

The course brief defines Milestone 2 as the Product & Inventory Analytics Engine plus customer analytics. Delivered:

- Warehouses, category hierarchy, supplier lead time and unit cost (migration `0002`).
- Inventory tracking, turnover (COGS ÷ average inventory), stock movement ledger.
- Weekly demand forecasting (pooled Random Forest, chronological holdout, compared with naive baselines).
- Low-stock alerts graded by days of cover vs lead time; order-up-to replenishment with safety stock.
- Customer behaviour analytics, K-Means RFM segmentation with silhouette, Davies-Bouldin and stability.
- Hybrid collaborative-filtering recommendations, click tracking, offline HitRate/Precision/Recall.
- Dashboard pages for inventory, customers, recommendations and the evaluation scorecard.

**Evaluation** (`reports/MILESTONE2_EVALUATION.md`): forecasting 84.2% (target 80%, met at category level), silhouette 0.34 (target 0.85, **not met**), HitRate@10 75.1% (target 75%, met).

## Deferred: transactional accuracy (previously planned for weeks 3–4)

- Add order idempotency key, order lifecycle + cancellations with stock compensation.
- Payment status and refund models, **test/sandbox only** until a compliant payment provider is integrated.
- Unit economics: gross/net GMV, fees, vendor commissions and consistent currency/tax conventions.
- Stock adjustment history and configurable low-stock alert thresholds.
- Add vendor/customer access-control matrix tests, concurrent checkout PostgreSQL tests, refunds and overflow tests.

**Exit:** every synthetic order has traceable stock movements and accounting invariants.

## Milestone 3: Weeks 5–6 — advanced analytics, APIs & reporting (done)

Delivered against the Milestone 3 implementation plan:

- FastAPI analytics services in `app/api/` (revenue, forecast, customer intelligence, recommendations, MLOps, workflows, reports).
- Advanced revenue analysis and vendor benchmarking (`app/analytics/revenue_analysis.py`).
- Churn-risk classification with a time-based label window and class balancing (`app/customer_intelligence/churn.py`).
- MLflow tracking and model registry with champion/challenger promotion; the API serves the production forecast.
- APScheduler workflows with run history, retries and success-rate reporting.
- Admin, vendor and customer BI dashboards with live KPIs, plus Excel and PDF exports.

**Evaluation** (`reports/MILESTONE3_EVALUATION.md`): API p95 169 ms (target 300 ms), dashboard consistency 100% (target 99%), workflow success 36/36 (target 100%).

**Still open from the earlier plan:** daily (instead of weekly) per-product forecasts with holiday features; an ETL pipeline from real source systems.

## Milestone 4: Weeks 7–8 — optimization, testing & finalization (done)

Delivered against the Milestone 4 plan:

- Production configuration (version 1.0.0), logging framework, system status with live checks, model monitoring (MAE and accuracy on recent weeks, relative health rules) and a seventh workflow, `monitor_models`.
- Executive KPI API and executive dashboard with highlights, risks and a one-page executive PDF.
- 100,000+ transaction scale test (106,844 transactions), integration, regression, documentation and Locust load tests.
- User acceptance testing in the app (tasks, questionnaire, live scoring) with a plan and import script.
- Hardened Docker images, production Docker Compose, Render blueprint, smoke test and backups.
- API reference generated from the code, architecture, deployment guide, operations manual, model reference, admin guide; all validated by `scripts/validate_docs.py`.

**Evaluation** (`reports/MILESTONE4_EVALUATION.md`): 106,844 transactions with every pipeline within its limit and all totals correct (met); API p95 180 ms at 100 users and 265 ms at 250 users, 0 errors; 500 users p95 2.6 s with 0 errors on one 2-core machine (**latency not met**, CPU-bound); UAT collecting real responses (pending); documentation 16 of 16 checks (met).

**Still open:** privacy consent and deletion flows for behaviour tracking, rate limiting, error tracking (e.g. Sentry), tagged releases; a payment-provider integration before any real money is processed.

## Solo development approach

The concept document names a multi-person team, but this implementation is a solo project. For the 16 October deadline, focus on a demonstrable API and dashboard: registration, approval, product catalog, order, inventory and analytics. Save trained machine learning, MLflow and scheduled ETL for later work. Maintain a short list of bugs and manual test cases instead of splitting work among team members.

## Release standard

- No code or passwords in `.env` committed to git.
- API endpoints have clear access controls and schema validation.
- Automated tests prove tenant data isolation, order financial calculations, stock safety and migrations.
- Admin/vendor/customer demo successful with dummy data.
- Documented, deployed API and dashboard URLs; alerting and backups configured.
- Claims about 99% or 98% source evaluation targets supported by an actual evaluation protocol and results.
