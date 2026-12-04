# Analytics model reference

One "model card" per analytical model: what it is for, its inputs, how it is trained and evaluated, how well it does, its limits, and how it is monitored and retrained. Code paths are relative to the repository root. Measured figures come from `reports/MILESTONE2_EVALUATION.md`, `reports/MILESTONE3_EVALUATION.md` and `reports/MILESTONE4_EVALUATION.md`.

| Model | Purpose | Registered as | Main metric | Latest result |
| --- | --- | --- | --- | --- |
| Demand forecaster | Weekly units per product, for stock and reorders | `InventoryForecast` | 1 − WAPE | 84.2% category level (target 80%) |
| Customer segmentation | Group customers by behaviour | logged run | silhouette | 0.34 (target 0.85, not met); stability 0.88 |
| Recommender | Personal product suggestions | logged run | HitRate@10 | 75.1% (target 75%); popularity 51.3% |
| Churn risk | Customers unlikely to order in 90 days | `ChurnRisk` | ROC AUC | 0.88 (recency rule 0.86) |
| Customer value | Expected spend in 12 months | heuristic | – | – |
| Segment picks | Products to promote per segment | rule (lift) | lift | – |

## Demand forecaster

* **Code:** `app/inventory/inventory_forecasting.py` (`DemandForecaster`), served by `app/forecasting/service.py`.
* **Inputs:** order lines (product, date, quantity) from non-cancelled orders, summed into complete weeks (Monday to Sunday); missing weeks count as zero.
* **Features** (only earlier weeks): sales 1, 2, 3, 4 and 52 weeks ago; 4, 8 and 13-week averages; share of the last 8 weeks with a sale; week of the year as sine and cosine. Everything is divided by the series' previous 13-week average so one model learns from every product and follows trends.
* **Algorithm:** one scikit-learn `RandomForestRegressor` (300 trees in evaluation, 150 in serving; minimum 5 samples per leaf; 60% of features per split) trained on all products together.
* **Output:** next 1-12 weeks per product with an approximate 80% range (training residuals widened by 1.8 and by √(weeks ahead)).
* **Evaluation:** chronological; the last 12 weeks are never seen in training and are forecast one week ahead at a time. Accuracy = 1 − WAPE, where WAPE = Σ|actual − forecast| ÷ Σ actual. Compared with last week, same week last year and 4-week average baselines.
* **Results:** category level 84.2%, store total 95.0%, single product 68.7% (same as a 4-week average). Real Olist data: top-20 categories 75.5%.
* **Limits:** single products sell a few units a week, so product-level accuracy is capped by randomness; no promotions, prices or holidays as features; weekly, not daily.
* **Registry:** `InventoryForecast` in MLflow; a new version becomes `production` only if its category accuracy is at least the current version's minus 0.5 points (champion/challenger).

## Customer segmentation

* **Code:** `app/customer/segmentation.py`.
* **Inputs:** per customer: days since last order (recency), number of orders (frequency), total spend (monetary).
* **Algorithm:** `K-Means` (k = 3 by default, k = 2-6 selectable; `n_init=10`) on log-transformed, standardised RFM.
* **Naming:** clusters are ranked by a value score of their centroids (more orders and spend, more recent = higher), never by cluster number: High value, Regular, Dormant (or Champions … Dormant for larger k).
* **Evaluation:** `silhouette` (−1 to 1), Davies-Bouldin, Calinski-Harabasz, and stability = mean adjusted Rand index of bootstrap re-fits.
* **Results:** silhouette 0.34 (target 0.85 not met; real customer behaviour is a continuum and 0.3-0.5 is typical), stability 0.88, best silhouette over k = 2-6 is 0.46. Real Olist customers: 0.43.
* **Limits:** three behavioural features only; no demographics or channel data.

## Recommender

* **Code:** `app/recommendation/recommendation.py` (`HybridRecommender`).
* **Inputs:** events per customer and product: view 1, wishlist 2, cart 3, purchase 5, dampened with log1p.
* **Algorithm:** item-to-item cosine similarity (collaborative filtering) blended 70/20/10 with the customer's category interest and product popularity. Already-bought (or, on the older endpoint, already-seen) and out-of-stock products are excluded. New customers get the most popular products (cold start). Each pick carries a reason.
* **Evaluation:** time split; train before a cutoff 60 days before the end, test on products each customer newly bought after it. `HitRate@10` (share of customers with at least one relevant item in their top 10), Precision@10, Recall@10, NDCG@10, catalogue coverage, compared with a popularity baseline.
* **Results:** HitRate@10 75.1% vs 51.3% for popularity; precision 10.7%; recall 60.4%.
* **Limits:** small catalogue (58 products) makes hits easier; no A/B test with real users yet; click-through is tracked live (`/api/recommendations/metrics`).

## Churn risk

* **Code:** `app/customer_intelligence/churn.py`; registered as `ChurnRisk`.
* **Label:** a customer churns if they place no order in the 90 days after a cutoff.
* **Features:** recency, frequency, spend, average order value, tenure, orders and spend in the last 90 days, average gap between orders.
* **Algorithm:** logistic regression with `class_weight='balanced'` after log1p and standardisation.
* **Evaluation:** time-based: train at cutoff T − 90 days, test at T. `ROC AUC`, precision, recall and top-decile lift, compared with a recency-only rule.
* **Results:** ROC AUC 0.88 vs 0.86 for the rule; precision 0.72; recall 0.81; lift 2.15. Risk bands: Low < 0.4 ≤ Medium < 0.7 ≤ High.
* **Limits:** the improvement over the simple rule is small; behaviour features only.

## Customer value (12 months)

Heuristic, not a trained model: recent monthly order rate × 12 × (1 − churn probability) × average order value (`clv_12m` in `churn.py`). Used to rank who to win back; not a financial forecast.

## Segment picks

For each segment, `lift` = a product's share among the segment's buyers ÷ its share among all buyers; at least 5 buyers in the segment (`app/recommendations/segment_recommendations.py`). Lift 2 means the segment buys it twice as often as average.

## Monitoring

Code: `app/monitoring/model_monitor.py`; shown on **System status** and in the executive PDF; API `GET /api/monitoring/models`.

* **Forecast:** re-fitted on everything except the last 8 complete weeks and scored on them, one week ahead, at category level. Reports **MAE** (units per category-week), accuracy (1 − WAPE), bias, and the same for a 4-week moving average.
  * Healthy: accuracy ≥ 80% and MAE ≤ 1.10 × the baseline's MAE.
  * Watch: accuracy 70-80%, or MAE more than 10% worse than the baseline.
  * Retraining required: accuracy below 70%.
  * The plan's sample rule used a fixed MAE (300); a fixed number means different things for small and large shops, so the rules are relative. Latest: MAE 10.7 vs 11.2 for the baseline, accuracy 82.6%, Healthy (demo data); 16.5 units on the 100,000-transaction dataset, Healthy.
* **Churn:** Healthy while ROC AUC ≥ the recency rule's AUC.
* **Recommender:** Healthy while HitRate@10 > the popularity baseline.

## Retraining

| What | When | How |
| --- | --- | --- |
| Forecast | daily 02:00 UTC (`retrain_forecast`) | train, log to MLflow, register, champion/challenger |
| Churn | daily 02:30 UTC (`retrain_churn`) | same, metric ROC AUC (tolerance 0.005) |
| Segmentation and recommender quality | daily 03:00 UTC (`evaluate_models`) | logged as MLflow runs |
| In the API | at most every 2 minutes after data changes | background refresh of cached models |

Any model can be retrained at once from **Models & workflows > Run now**.
