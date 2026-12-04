# ShopSense API reference

ShopSense 1.0.0. This file is generated from the code by `python -m scripts.build_api_docs`; do not edit it by hand.
Interactive documentation with "Try it out" is served by the API at `/docs` (Swagger UI) and `/redoc`.

## Conventions

* **Base URL:** `http://localhost:8000` locally, or your deployed API URL.
* **Authentication:** sign in with `POST /api/auth/login` (`{"email": ..., "password": ...}`), then send
  `Authorization: Bearer <access_token>` on every request. Tokens expire after `JWT_EXPIRES_MINUTES` (default 120).
* **Roles:** `admin` sees the whole marketplace; `vendor` sees only its own products, orders and customers (other
  vendors are anonymous); `customer` sees its own orders and recommendations. "Public" needs no token.
* **Errors:** JSON `{"detail": "..."}` with 400 (bad input), 401 (no or expired token), 403 (wrong role or someone
  else's data), 404 (not found), 409 (duplicate), 422 (validation; `detail` lists the fields).
* **Analytics freshness:** heavy analytics answers include a `meta` block: `fresh`, `orders_behind`, `computed_at`.
  Live KPIs (`/api/live/kpis`) are always exact.
* **Timing:** every response has a `Server-Timing: app;dur=<ms>` header.

Example:

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo.admin@example.com","password":"DemoAdmin123!"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s localhost:8000/api/executive -H "Authorization: Bearer $TOKEN"
```

## Endpoints by area

- [System](#system) (2)
- [Authentication](#authentication) (4)
- [Vendors](#vendors) (3)
- [Products & Inventory](#products--inventory) (5)
- [Orders](#orders) (2)
- [Customer Insights](#customer-insights) (2)
- [Analytics & Reporting](#analytics--reporting) (8)
- [Inventory Intelligence](#inventory-intelligence) (7)
- [Warehouses & Categories](#warehouses--categories) (4)
- [Customer Analytics](#customer-analytics) (2)
- [Recommendations](#recommendations) (6)
- [Revenue Analytics](#revenue-analytics) (7)
- [Customer Intelligence](#customer-intelligence) (3)
- [Forecasting](#forecasting) (3)
- [MLOps & Workflows](#mlops--workflows) (8)
- [Administration & Executive](#administration--executive) (11)

## System

### `GET /health`

**Access:** Public  
**Summary:** Health

Responses: 200

### `GET /ready`

**Access:** Public  
**Summary:** Ready

Responses: 200

## Authentication

### `POST /api/auth/login`

**Access:** Public  
**Summary:** Login

Request body `LoginRequest`:

| Field | Type | Required |
| --- | --- | --- |
| `email` | string | yes |
| `password` | string | yes |

Responses: 200, 422

### `GET /api/auth/me`

**Access:** Signed in (any role)  
**Summary:** Me

Responses: 200

### `POST /api/auth/register/customer`

**Access:** Public  
**Summary:** Register Customer

Request body `CustomerRegister`:

| Field | Type | Required |
| --- | --- | --- |
| `full_name` | string | yes |
| `email` | string | yes |
| `password` | string | yes |

Responses: 201, 422

### `POST /api/auth/register/vendor`

**Access:** Public  
**Summary:** Register Vendor

Request body `VendorRegister`:

| Field | Type | Required |
| --- | --- | --- |
| `business_name` | string | yes |
| `owner_name` | string | yes |
| `email` | string | yes |
| `phone` | string | yes |
| `category` | string | yes |
| `password` | string | yes |

Responses: 201, 422

## Vendors

### `GET /api/vendors`

**Access:** admin  
**Summary:** List Vendors

Responses: 200

### `GET /api/vendors/me`

**Access:** vendor  
**Summary:** My Vendor

Responses: 200

### `PATCH /api/vendors/{vendor_id}/status`

**Access:** admin  
**Summary:** Set Vendor Status

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `vendor_id` | path | integer | yes | - |
| `status` | query | string | yes | - |

Responses: 200, 422

## Products & Inventory

### `GET /api/products`

**Access:** Public  
**Summary:** List Products

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `search` | query | string | no | - |
| `category` | query | string | no | - |
| `limit` | query | integer | no | default 100, minimum 1, maximum 500 |

Responses: 200, 422

### `POST /api/products`

**Access:** vendor  
**Summary:** Add Product

Request body `ProductIn`:

| Field | Type | Required |
| --- | --- | --- |
| `name` | string | yes |
| `description` | string | no |
| `category` | string | yes |
| `price` | number or string | yes |
| `quantity` | integer | no |
| `low_stock_threshold` | integer | no |
| `unit_cost` | number or string | no |
| `warehouse_id` | integer | no |
| `lead_time_days` | integer | no |

Responses: 201, 422

### `GET /api/products/mine`

**Access:** vendor  
**Summary:** My Products

Responses: 200

### `PATCH /api/products/{product_id}`

**Access:** admin, vendor  
**Summary:** Update Product

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `product_id` | path | integer | yes | - |

Request body `ProductUpdate`:

| Field | Type | Required |
| --- | --- | --- |
| `name` | string | no |
| `description` | string | no |
| `category` | string | no |
| `price` | number or string | no |
| `unit_cost` | number or string | no |
| `is_active` | boolean | no |

Responses: 200, 422

### `PUT /api/products/{product_id}/inventory`

**Access:** admin, vendor  
**Summary:** Update Inventory

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `product_id` | path | integer | yes | - |

Request body `InventorySet`:

| Field | Type | Required |
| --- | --- | --- |
| `quantity` | integer | yes |
| `low_stock_threshold` | integer | no |
| `warehouse_id` | integer | no |
| `lead_time_days` | integer | no |

Responses: 200, 422

## Orders

### `GET /api/orders`

**Access:** admin, vendor, customer  
**Summary:** List Orders

Responses: 200

### `POST /api/orders`

**Access:** customer  
**Summary:** Place Order

Request body `OrderCreate`:

| Field | Type | Required |
| --- | --- | --- |
| `items` | list of OrderLine | yes |

Responses: 201, 422

## Customer Insights

### `POST /api/customers/interactions`

**Access:** customer  
**Summary:** Log Interaction

Request body `InteractionCreate`:

| Field | Type | Required |
| --- | --- | --- |
| `product_id` | integer | yes |
| `event_type` | string | yes |

Responses: 201, 422

### `GET /api/customers/recommendations/me`

**Access:** customer  
**Summary:** Recommendations

Hybrid collaborative-filtering recommendations, excluding anything the customer has already viewed, carted or bought. ``/api/recommendations/me`` returns the same engine's picks with scores and reasons.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `limit` | query | integer | no | default 8, minimum 1, maximum 30 |

Responses: 200, 422

## Analytics & Reporting

### `GET /api/analytics/customer-segments`

**Access:** admin, vendor  
**Summary:** Customer Segments

Responses: 200

### `GET /api/analytics/forecast`

**Access:** admin, vendor  
**Summary:** Forecast

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `product_id` | query | integer | yes | - |
| `days` | query | integer | no | default 7, minimum 1, maximum 30 |

Responses: 200, 422

### `GET /api/analytics/sales.csv`

**Access:** admin, vendor  
**Summary:** Export Sales

Responses: 200

### `GET /api/analytics/sales.pdf`

**Access:** admin, vendor  
**Summary:** Export Sales Pdf

One-page executive overview; CSV contains transaction detail.

Responses: 200

### `GET /api/analytics/summary`

**Access:** admin, vendor  
**Summary:** Summary

Responses: 200

### `GET /api/analytics/top-products`

**Access:** admin, vendor  
**Summary:** Top Products

Responses: 200

### `GET /api/analytics/trends`

**Access:** admin, vendor  
**Summary:** Trends

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `days` | query | integer | no | default 30, minimum 1, maximum 365 |

Responses: 200, 422

### `GET /api/analytics/vendors`

**Access:** admin  
**Summary:** Vendors

Responses: 200

## Inventory Intelligence

### `GET /api/inventory/alerts`

**Access:** admin, vendor  
**Summary:** Alerts

Products at or below reorder level, or forecast to run out within lead time.

Responses: 200

### `GET /api/inventory/forecast/{product_id}`

**Access:** admin, vendor  
**Summary:** Forecast

Weekly demand forecast from the pooled Random Forest (moving average if history is short).

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `product_id` | path | integer | yes | - |
| `weeks` | query | integer | no | default 4, minimum 1, maximum 12 |

Responses: 200, 422

### `GET /api/inventory/movements/{product_id}`

**Access:** admin, vendor  
**Summary:** Movements

Immutable stock movement ledger (sales, restocks, manual adjustments).

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `product_id` | path | integer | yes | - |
| `limit` | query | integer | no | default 100, minimum 1, maximum 1000 |

Responses: 200, 422

### `GET /api/inventory/overview`

**Access:** admin, vendor  
**Summary:** Overview

Dashboard KPIs: stock, low stock, turnover, forecast demand, reorder needs.

Responses: 200

### `GET /api/inventory/replenishment`

**Access:** admin, vendor  
**Summary:** Replenishment

Recommended order quantities (order-up-to policy with safety stock).

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `service_level` | query | number | no | default 0.95, minimum 0.8, maximum 0.99 |
| `review_days` | query | integer | no | default 7, minimum 1, maximum 60 |
| `include_all` | query | boolean | no | default False |

Responses: 200, 422

### `GET /api/inventory/status`

**Access:** admin, vendor  
**Summary:** Status

Every product with stock status, forecast daily demand and days of cover.

Responses: 200

### `GET /api/inventory/turnover`

**Access:** admin, vendor  
**Summary:** Turnover

Inventory turnover per product and for the whole portfolio.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `days` | query | integer | no | default 90, minimum 7, maximum 365 |

Responses: 200, 422

## Warehouses & Categories

### `GET /api/categories`

**Access:** Public  
**Summary:** List Categories

Category tree, e.g. Electronics > Mobile, Laptop.

Responses: 200

### `POST /api/categories`

**Access:** admin  
**Summary:** Add Category

Request body `CategoryIn`:

| Field | Type | Required |
| --- | --- | --- |
| `name` | string | yes |
| `parent_id` | integer | no |

Responses: 201, 422

### `GET /api/warehouses`

**Access:** admin, vendor  
**Summary:** List Warehouses

Responses: 200

### `POST /api/warehouses`

**Access:** admin  
**Summary:** Add Warehouse

Request body `WarehouseIn`:

| Field | Type | Required |
| --- | --- | --- |
| `name` | string | yes |
| `location` | string | no |

Responses: 201, 422

## Customer Analytics

### `GET /api/customer-analytics/overview`

**Access:** admin, vendor  
**Summary:** Overview

Average spending, order value, repeat rate, top customers and the view-cart-buy funnel.

Responses: 200

### `GET /api/customer-analytics/segments`

**Access:** admin, vendor  
**Summary:** Segments

K-Means on log recency, frequency and spend; ``auto_k`` picks k by silhouette.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `k` | query | integer | no | default 3 |
| `auto_k` | query | boolean | no | default False |

Responses: 200, 422

## Recommendations

### `GET /api/evaluation/milestone2`

**Access:** admin, vendor  
**Summary:** Milestone2 Report

Latest offline evaluation (scripts/evaluate_milestone2.py) against the Milestone 2 targets.

Responses: 200

### `GET /api/recommend/{customer_id}`

**Access:** admin  
**Summary:** For Customer

Path named in the Milestone 3 plan: hybrid recommendations for any customer (admin).

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `customer_id` | path | integer | yes | - |
| `limit` | query | integer | no | default 5, minimum 1, maximum 30 |

Responses: 200, 422

### `POST /api/recommendations/feedback`

**Access:** customer  
**Summary:** Feedback

Record that recommendations were shown (impression) or opened (click).

Request body `RecommendationFeedback`:

| Field | Type | Required |
| --- | --- | --- |
| `event` | string | yes |
| `product_ids` | list of integer | yes |

Responses: 201, 422

### `GET /api/recommendations/me`

**Access:** customer  
**Summary:** My Recommendations

Hybrid collaborative-filtering picks with a score and a plain-language reason.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `limit` | query | integer | no | default 8, minimum 1, maximum 30 |

Responses: 200, 422

### `GET /api/recommendations/metrics`

**Access:** admin  
**Summary:** Metrics

Live click-through rate and purchases that followed a recommendation click.

Responses: 200

### `GET /api/recommendations/segments`

**Access:** admin, vendor  
**Summary:** By Segment

Products each K-Means segment buys more than average (lift).

Responses: 200

## Revenue Analytics

### `GET /api/analytics/revenue`

**Access:** admin, vendor  
**Summary:** Revenue Analysis

Responses: 200

### `GET /api/analytics/vendor-performance`

**Access:** admin, vendor  
**Summary:** Vendor Performance

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `limit` | query | integer | no | default 50, minimum 1, maximum 500 |

Responses: 200, 422

### `GET /api/live/kpis`

**Access:** admin, vendor  
**Summary:** Live

Real-time KPIs straight from the database.

Responses: 200

### `GET /api/live/version`

**Access:** admin, vendor  
**Summary:** Version

Cheap fingerprint of the data; changes whenever orders, stock or events change.

Responses: 200

### `GET /api/revenue/benchmark`

**Access:** admin, vendor  
**Summary:** Benchmark

Vendor ranking (admin). Vendors get their own row and anonymous marketplace figures.

Responses: 200

### `GET /api/revenue/cohorts`

**Access:** admin, vendor  
**Summary:** Cohorts

Monthly acquisition cohorts and the share of each that bought again.

Responses: 200

### `GET /api/revenue/overview`

**Access:** admin, vendor  
**Summary:** Overview

Growth, monthly/weekly/daily series, category mix and Pareto concentration.

Responses: 200

## Customer Intelligence

### `GET /api/analytics/customers`

**Access:** admin, vendor  
**Summary:** Customer Metrics

Path named in the Milestone 3 plan: customer count and average spend.

Responses: 200

### `GET /api/customer-intelligence/at-risk`

**Access:** admin, vendor  
**Summary:** At Risk

Highest-spending customers with a high churn risk.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `limit` | query | integer | no | default 20, minimum 1, maximum 50 |

Responses: 200, 422

### `GET /api/customer-intelligence/overview`

**Access:** admin, vendor  
**Summary:** Overview

Churn risk counts, value at risk, per-segment value and model quality.

Responses: 200

## Forecasting

### `GET /api/forecast/model`

**Access:** admin  
**Summary:** Model Info

Which model is serving forecasts, and the InventoryForecast registry versions.

Responses: 200

### `GET /api/forecast/summary`

**Access:** admin, vendor  
**Summary:** Summary

Next 4 weeks of demand vs stock for every product (projected stock and shortfall).

Responses: 200

### `GET /api/forecast/{product_id}`

**Access:** admin, vendor  
**Summary:** Product

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `product_id` | path | integer | yes | - |
| `weeks` | query | integer | no | default 4, minimum 1, maximum 12 |

Responses: 200, 422

## MLOps & Workflows

### `GET /api/evaluation/milestone3`

**Access:** admin, vendor  
**Summary:** Milestone3 Report

Latest result of scripts/evaluate_milestone3.py.

Responses: 200

### `GET /api/mlops/models`

**Access:** admin  
**Summary:** Models

Registered models, versions, aliases (production / challenger) and metrics.

Responses: 200

### `GET /api/mlops/runs`

**Access:** admin  
**Summary:** Runs

Most recent MLflow runs across the ShopSense experiments.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `limit` | query | integer | no | default 20, minimum 1, maximum 100 |

Responses: 200, 422

### `GET /api/reports/business.pdf`

**Access:** admin, vendor  
**Summary:** Pdf

PDF report with KPIs, revenue chart, benchmark, customer risk and stock shortfalls.

Responses: 200

### `GET /api/reports/business.xlsx`

**Access:** admin, vendor  
**Summary:** Excel

Excel workbook: summary, revenue, categories, benchmark, customers, segment picks, forecast.

Responses: 200

### `GET /api/workflows`

**Access:** admin  
**Summary:** Workflows

Every job with its schedule, run counts and success rate.

Responses: 200

### `GET /api/workflows/runs`

**Access:** admin  
**Summary:** Workflow Runs

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `job` | query | string | no | - |
| `limit` | query | integer | no | default 50, minimum 1, maximum 500 |

Responses: 200, 422

### `POST /api/workflows/{job}/run`

**Access:** admin  
**Summary:** Trigger

Run a job now. ``wait=true`` returns the finished run; otherwise it runs in the background.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `job` | path | string | yes | - |
| `wait` | query | boolean | no | default False |

Responses: 202, 422

## Administration & Executive

### `GET /api/evaluation/milestone4`

**Access:** admin, vendor  
**Summary:** Milestone4 Report

Latest result of scripts/evaluate_milestone4.py.

Responses: 200

### `GET /api/executive`

**Access:** admin, vendor  
**Summary:** Executive

Executive KPIs vs the previous 30 days, top performers, risks, 4-week forecast value and highlights.

Responses: 200

### `GET /api/monitoring/logs`

**Access:** admin  
**Summary:** Logs

Last lines of the application or access log.

| Parameter | In | Type | Required | Default / limits |
| --- | --- | --- | --- | --- |
| `name` | query | string | no | default shopsense.log, pattern ^(shopsense|access)\.log$ |
| `lines` | query | integer | no | default 50, minimum 1, maximum 500 |

Responses: 200, 422

### `GET /api/monitoring/models`

**Access:** admin  
**Summary:** Model Monitoring

Forecast MAE and accuracy on recent weeks, churn and recommender quality, with a health status per model.

Responses: 200

### `GET /api/reports/executive.pdf`

**Access:** admin, vendor  
**Summary:** Executive Pdf

One-page executive report (board pack).

Responses: 200

### `GET /api/system-status`

**Access:** admin  
**Summary:** Status

Live health of every component: API, database, MLflow, models, workflows, snapshots, dashboard, docs.

Responses: 200

### `POST /api/uat/feedback`

**Access:** admin, vendor, customer  
**Summary:** Submit Feedback

Store one completed acceptance-test questionnaire for the signed-in user.

Request body `Feedback`:

| Field | Type | Required |
| --- | --- | --- |
| `tester` | string | no |
| `tasks_completed` | integer | yes |
| `tasks_total` | integer | yes |
| `q_overall` | integer | yes |
| `q_ease` | integer | yes |
| `q_dashboards` | integer | yes |
| `q_accuracy` | integer | yes |
| `q_insights` | integer | yes |
| `q_speed` | integer | yes |
| `would_recommend` | integer | yes |
| `comments` | string | no |

Responses: 201, 422

### `GET /api/uat/summary`

**Access:** admin  
**Summary:** Uat Summary

Satisfaction among admins and vendors, per question and per role, computed from stored responses.

Responses: 200

### `GET /api/uat/tasks`

**Access:** admin, vendor, customer  
**Summary:** Uat Tasks

The acceptance-test tasks for the signed-in user's role, and the questionnaire.

Responses: 200

### `GET /executive`

**Access:** admin, vendor  
**Summary:** Executive KPIs (plan path)

Executive KPIs vs the previous 30 days, top performers, risks, 4-week forecast value and highlights.

Responses: 200

### `GET /system-status`

**Access:** admin  
**Summary:** System status (plan path)

Live health of every component: API, database, MLflow, models, workflows, snapshots, dashboard, docs.

Responses: 200
