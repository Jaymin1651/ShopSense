"""Model monitoring: is each model still good enough on recent data?

Forecast health is measured, not assumed. The pooled weekly Random Forest is
re-fitted on everything except the last ``recent_weeks`` and scored on them
(one week ahead at a time, the way the reorder plan uses it):

* MAE        mean absolute error in units per category-week
* accuracy   1 - WAPE (the Milestone 2 metric)
* baseline   the same numbers for a 4-week moving average

Status rules (thresholds below):

* Healthy             accuracy >= 80 % and MAE no worse than the baseline's x 1.10
* Watch               accuracy 70-80 %, or MAE worse than the baseline by more than 10 %
* Retraining required accuracy < 70 %

The plan's sample rule ``mae > 300 -> retrain`` uses a fixed number; a fixed
MAE means different things for a shop selling 50 or 5,000 units a week, so
the rules here are relative.

Churn and recommendation health come from their latest evaluations in the
MLflow registry (ROC AUC vs the recency-only rule; hit rate vs popularity).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from app.inventory.inventory_forecasting import evaluate, weekly_series

ACCURACY_HEALTHY = 80.0
ACCURACY_RETRAIN = 70.0
MAE_TOLERANCE = 1.10
RECENT_WEEKS = 8


def monitor(mae: float, baseline_mae: float | None = None, accuracy: float | None = None) -> str:
    """Plan step 14, made relative: returns 'Healthy', 'Watch' or 'Retraining required'."""
    if accuracy is not None and accuracy < ACCURACY_RETRAIN:
        return 'Retraining required'
    worse_than_baseline = baseline_mae is not None and mae > baseline_mae * MAE_TOLERANCE
    if (accuracy is not None and accuracy < ACCURACY_HEALTHY) or worse_than_baseline:
        return 'Watch'
    return 'Healthy'


def forecast_health(sales: pd.DataFrame, recent_weeks: int = RECENT_WEEKS, n_estimators: int = 150) -> dict:
    """Score the forecaster on the most recent complete weeks at category level."""
    if sales.empty or 'category' not in sales:
        return {'model': 'InventoryForecast', 'status': 'No data', 'reason': 'No sales yet.'}
    weekly = weekly_series(sales, 'category')
    try:
        result = evaluate(weekly, holdout_weeks=recent_weeks, n_estimators=n_estimators)
    except ValueError as exc:
        return {'model': 'InventoryForecast', 'status': 'No data', 'reason': str(exc)}
    rf, ma = result['methods']['random_forest'], result['methods']['moving_average_4']
    status = monitor(rf['mae'], ma['mae'], rf['accuracy_pct'])
    return {
        'model': 'InventoryForecast', 'status': status,
        'mae': rf['mae'], 'baseline_mae': ma['mae'], 'accuracy_pct': rf['accuracy_pct'],
        'baseline_accuracy_pct': ma['accuracy_pct'], 'bias_pct': rf['bias_pct'], 'rmse': rf['rmse'],
        'window': f"last {recent_weeks} complete weeks from {result['holdout_start']}",
        'series': result['series'], 'level': 'category-week',
        'rule': (f'Healthy: accuracy >= {ACCURACY_HEALTHY:.0f}% and MAE <= {MAE_TOLERANCE:.2f} x baseline; '
                 f'retrain below {ACCURACY_RETRAIN:.0f}%'),
    }


def registry_health() -> list[dict]:
    """Churn and recommender quality from the latest MLflow runs (if MLflow is on)."""
    from app.mlflow_tracking import tracking
    out = []
    if not tracking.ENABLED:
        return out
    try:
        reg = tracking.registry_overview()
        churn = next((m for m in reg['models'] if m['name'] == 'ChurnRisk'), None)
        if churn and churn['production_version']:
            prod = next(v for v in churn['versions'] if v['version'] == churn['production_version'])
            auc, base = prod['metrics'].get('roc_auc'), prod['metrics'].get('baseline_recency_auc')
            status = 'Healthy' if auc and base and auc >= base else 'Watch' if auc and auc >= 0.7 else 'Retraining required'
            out.append({'model': 'ChurnRisk', 'status': status, 'roc_auc': auc, 'baseline_auc': base,
                        'version': churn['production_version']})
        runs = [r for r in tracking.recent_runs(50) if r['experiment'] == 'shopsense-recommendation']
        if runs:
            m = runs[0]['metrics']
            hit, pop = m.get('hybrid_hit_rate_at_10_pct'), m.get('popularity_baseline_hit_rate_at_10_pct')
            status = 'Healthy' if hit and pop and hit > pop else 'Watch'
            out.append({'model': 'Recommender', 'status': status, 'hit_rate_at_10_pct': hit,
                        'popularity_hit_rate_pct': pop})
    except Exception as exc:  # registry unreachable: report, do not fail the caller
        out.append({'model': 'MLflow registry', 'status': 'Unavailable', 'reason': str(exc)[:200]})
    return out


def model_health(sales: pd.DataFrame) -> dict:
    models = [forecast_health(sales)] + registry_health()
    order = {'Retraining required': 0, 'Unavailable': 1, 'Watch': 2, 'No data': 3, 'Healthy': 4}
    worst = min((m['status'] for m in models), key=lambda s: order.get(s, 2))
    return {'overall': worst, 'models': models, 'checked_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
