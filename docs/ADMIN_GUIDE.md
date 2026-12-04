# Administrator guide

How to run the ShopSense marketplace day to day from the dashboard. For installation see the [Deployment guide](DEPLOYMENT_GUIDE.md); for routine checks and incidents see the [Operations manual](OPERATIONS_MANUAL.md); for every endpoint see the [API reference](API_DOCUMENTATION.md).

## Roles

| Role | Can | Cannot |
| --- | --- | --- |
| admin | See and manage the whole marketplace: approve vendors, warehouses and categories, all analytics, models, workflows, system status, acceptance-test results | – |
| vendor | Manage own products and stock; see own sales, customers, forecasts, reports and an anonymous benchmark against other vendors | See other vendors' data |
| customer | Browse, order, see own orders and recommendations | See analytics |

The first admin is created from `ADMIN_EMAIL` / `ADMIN_PASSWORD` when the API starts (or `python -m scripts.bootstrap_admin`). Vendors and customers register themselves on the sign-in page.

## Vendors

1. A business registers on the sign-in page as a vendor; its status is *pending* and its products stay hidden.
2. In **Overview > Vendors**, approve or reject it. Only approved vendors' products are sold and recommended.
3. Suspending a vendor hides its products immediately; its history stays in the analytics.
4. Warehouses and the category tree are managed in **Inventory > All stock** (admin only).

## Dashboards

The menu shows only the pages for your role.

| Menu item | For | What it answers |
| --- | --- | --- |
| Overview | admin, vendor | Sales, orders and stock at a glance; vendor approvals; order history; Milestone 1 reports |
| Shop | customer | Browse the catalogue and place orders |
| Executive dashboard | admin, vendor | The business in one screen: revenue vs the previous 30 days, highlights, risks (stock-outs, churn, vendor concentration), 4-week forecast value; one-page executive PDF |
| BI dashboard | admin | Live KPIs every 5 s, revenue trend and growth, segments, recommendation engine, 4-week inventory forecast, vendor benchmarking, customer intelligence, Excel/PDF exports |
| My business | vendor | Own live sales, benchmark against other vendors, monthly revenue, stock in 4 weeks, own reports |
| My account | customer | Own orders, spending and picks |
| Picked for you | customer | Personal recommendations with reasons |
| Inventory | admin, vendor | Stock runway, alerts, reorder plan, demand forecast, turnover, stock history, warehouses and categories |
| Customers | admin, vendor | Spending, repeat buyers, K-Means segments, buying funnel, top customers |
| Recommendations | admin, vendor | Click-through and offline accuracy of the recommender |
| Models & workflows | admin | MLflow registry (production vs challenger), training runs, scheduled jobs, Run now |
| System status | admin | Live checks of every component, model validation (MAE), performance and acceptance results, deployment, recent log |
| Acceptance testing | everyone | Test tasks and questionnaire; admins also see the results |
| Inventory Intelligence & Customer Analytics | admin, vendor | Milestone 2 results: forecasting, segmentation, recommendations vs targets |
| Advanced Analytics, APIs & Reporting | admin, vendor | Milestone 3 results: API speed, consistency, workflows vs targets |
| Optimization, Testing & Finalization | admin, vendor | Milestone 4 results: 100k-transaction scale, load test, acceptance testing, documentation |
| Historical data (Olist) | everyone | Real public e-commerce data for comparison |

**Reading freshness.** Live numbers (top strip of the BI dashboard and My business) are always exact. Heavier panels say when they were computed and, if new orders arrived since, how many they are behind; they catch up within about a minute.

## Workflows

Seven jobs run on a schedule (list and times in the [Operations manual](OPERATIONS_MANUAL.md)). In **Models & workflows > Workflows** you can see every run, its result and time, and press **Run now**. Typical uses: after loading new data, run *refresh snapshots*; after a big catalogue change, run *retrain forecast*. A model only replaces the one in production if it scores at least as well.

## Reports

| Report | Where | Contents |
| --- | --- | --- |
| Executive PDF (one page) | Executive dashboard > Prepare executive PDF | KPIs vs previous period, highlights, revenue and forecast chart, vendors and categories, risks, model health |
| Business Excel | BI dashboard > Exports (vendors: My business) | Summary, monthly revenue with chart, categories, vendor benchmark, customers and churn, segment picks, forecast and reorder |
| Business PDF | same | KPIs, revenue chart, category mix, benchmark, customer risk, segment picks, stock shortfalls |
| Sales CSV / overview PDF | Overview > Reports | Milestone 1 transaction exports |
| Scheduled | `reports/generated/` on the server, daily 06:00 UTC | Business Excel and PDF, last 7 kept |

Vendors only ever receive their own data in every report.

## Acceptance testing

Follow the [UAT plan](UAT_PLAN.md): give admins and vendors the tasks on the **Acceptance testing** page, collect at least 10 responses (3+ of each), and read **Acceptance testing > Results**. Paper or online-form answers are imported with `python -m scripts.uat_import FILE.csv`.

## Good practice

* Change the bootstrap admin password after first sign-in and create personal admin accounts.
* Never load demo data (`scripts.seed_milestone2`) into production; the script refuses when `ENVIRONMENT=production`.
* Before sharing an export outside the company, check it contains only what the recipient may see.
