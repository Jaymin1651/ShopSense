# User acceptance testing plan

This plan is how ShopSense checks the Milestone 4 criterion "user acceptance testing reports ≥ 85% satisfaction among marketplace administrators and vendor stakeholders". The result is computed from real answers; no figure in the report is typed in.

## Participants

| Group | Minimum | Who | Account to use |
| --- | --- | --- | --- |
| Marketplace administrators | 3 (aim for 5+) | People who would run the marketplace: mentor, classmates in an operations role, a shop manager | `demo.admin@example.com` (or a personal admin account) |
| Vendors | 3 (aim for 10+) | People who sell or would sell online: small shop owners, classmates acting as sellers | `vendor1@shopsense.example` to `vendor5@shopsense.example` |
| Customers (optional) | any | Shoppers; reported separately, not counted in the criterion | `shopperN@shopsense.example` |

A result is **valid** only with at least **10 admin + vendor responses, including 3 of each**. Fewer than that shows "Collecting responses", never a pass. Demo passwords are in the README; on a shared server, create personal accounts instead.

## Session (about 15 minutes per tester)

1. Give the tester the dashboard address and their sign-in. Do not demonstrate first; a short sentence about ShopSense is enough.
2. They open **Acceptance testing** in the menu, read the tasks, and try each one in ShopSense.
3. Observe without helping. If they are stuck for two minutes, note it and let them move on.
4. They tick the tasks they completed, answer the questionnaire and add comments, then press **Submit feedback**.

## Tasks

The same tasks are shown on the Acceptance testing page for the signed-in role (`app/uat/summary.py`).

**Administrators**

1. Find total revenue and its change on the previous 30 days (Executive dashboard).
2. Name the top vendor and the top category for the last 90 days.
3. Find which products will run out before restock (Inventory > Alerts).
4. Check that every system component is OK (System status).
5. Download the executive PDF report.
6. Find how many customers are at high churn risk (BI dashboard > Customer intelligence).

**Vendors**

1. Find your rank and score against other vendors (My business).
2. Find which of your products need reordering and how many units (Inventory > Reorder plan).
3. Read the demand forecast for one of your products (Inventory > Demand forecast).
4. Download your Excel report.
5. Find your best-selling category this quarter.

## Questionnaire

Seven questions, answered 1 to 5. The first is satisfaction (1 = very dissatisfied, 5 = very satisfied); the others are statements (1 = strongly disagree, 5 = strongly agree).

| Key | Question |
| --- | --- |
| `q_overall` | Overall, how satisfied are you with ShopSense? |
| `q_ease` | ShopSense is easy to use. |
| `q_dashboards` | The dashboards show the information I need for my work. |
| `q_accuracy` | I trust the numbers shown (sales, stock, forecasts). |
| `q_insights` | Forecasts, alerts and recommendations would help me make decisions. |
| `q_speed` | Pages and reports load fast enough. |
| `would_recommend` | I would recommend ShopSense to other marketplace sellers or managers. |

Plus an optional name and free-text comments ("What worked well, and what should change?").

## How satisfaction is calculated

* **Satisfaction (the criterion)** = the share of administrator and vendor testers who answer `q_overall` with 4 or 5. This is the standard CSAT measure. Target: **≥ 85%**.
* **Agreement per question** = share answering 4 or 5, shown on the Results tab and in the report, to see *what* drives satisfaction.
* **Task completion** = tasks ticked ÷ tasks given, per role.
* Customers' answers are stored and shown, but not counted in the criterion.

Results appear live on **Acceptance testing > Results** (admins), on **System status**, and in `reports/MILESTONE4_EVALUATION.md` after `python -m scripts.evaluate_milestone4 --stages uat`.

## Collecting answers outside the app

Answers on paper or in an online form (for example Google Forms with the same seven questions) can be imported: fill `docs/uat_responses_template.csv` (one row per tester; replace the example row) and run `python -m scripts.uat_import FILE.csv`. Rows with a missing or out-of-range answer are rejected and listed.

## Acting on the results

* Any question below 85% agreement: read the comments for that area, fix the top issue, and re-test with at least three new testers.
* Tasks completed by fewer than 80% of testers point to a navigation or wording problem on that page.
* Keep the CSV export of responses with the project report as evidence.
