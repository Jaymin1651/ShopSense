"""Regression tests: each model must keep the quality it was accepted with.

Run on the committed, seeded demo data (data/*.csv), so results are
reproducible. Thresholds sit a little below the accepted results in
reports/MILESTONE2_EVALUATION.md, so ordinary randomness passes but a real
regression (a bug in features, leakage removed, a broken blend) fails.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.customer.analytics import customer_stats
from app.customer.segmentation import segment_customers
from app.customer_intelligence.churn import train_and_evaluate
from app.inventory.inventory_forecasting import DemandForecaster, evaluate, weekly_series
from app.recommendation.recommendation import HybridRecommender, build_events, evaluate as evaluate_recs

DATA = Path(__file__).resolve().parents[1] / 'data'


@pytest.fixture(scope='module')
def demo():
    tx = pd.read_csv(DATA / 'transactions.csv')
    products = pd.read_csv(DATA / 'products.csv')
    return {'tx': tx.merge(products[['product_id', 'category']], on='product_id'), 'products': products,
            'interactions': pd.read_csv(DATA / 'interactions.csv')}


def test_forecast_accuracy_holds(demo):
    result = evaluate(weekly_series(demo['tx'], 'category'), holdout_weeks=12, n_estimators=120)
    assert result['model_accuracy_pct'] >= 82.0                      # accepted: 84.2
    assert result['model_accuracy_pct'] > result['methods']['naive']['accuracy_pct']
    assert abs(result['methods']['random_forest']['bias_pct']) < 10


def test_forecast_shape(demo):
    weekly = weekly_series(demo['tx'], 'product_id')
    model = DemandForecaster(n_estimators=30).fit(weekly)
    out = model.forecast_many(weekly, 12)
    assert len(out) == weekly['series'].nunique() and all(len(v) == 12 for v in out.values())
    assert all(r['lower'] <= r['forecast'] <= r['upper'] for v in out.values() for r in v)


def test_recommendation_relevance_holds(demo):
    events = build_events(demo['interactions'], demo['tx'])
    result = evaluate_recs(events, demo['products'].rename(columns={'product_name': 'name'}), k=10, test_days=60)
    hybrid, pop = result['models']['hybrid'], result['models']['popularity_baseline']
    assert hybrid['hit_rate_at_10_pct'] >= 72.0                       # accepted: 75.1
    assert hybrid['hit_rate_at_10_pct'] > pop['hit_rate_at_10_pct'] + 10


def test_recommend_returns_products(demo):
    model = HybridRecommender().fit(build_events(demo['interactions'], demo['tx']))
    picks = model.recommend(int(demo['tx']['customer_id'].iloc[0]), k=5)
    assert len(picks) == 5 and all(p['reason'] for p in picks)


def test_churn_model_holds(demo):
    m = train_and_evaluate(demo['tx'], 90)['metrics']
    assert m['roc_auc'] >= 0.85 and m['roc_auc'] >= m['baseline_recency_auc'] - 0.01   # accepted: 0.88 vs 0.86


def test_segmentation_stays_stable(demo):
    result = segment_customers(customer_stats(demo['tx']), k=3, stability_runs=5)
    assert 0.25 <= result['metrics']['silhouette'] <= 0.5             # accepted: 0.34
    assert result['metrics']['stability_ari'] >= 0.8
    assert list(result['profiles']['segment']) == ['High value', 'Regular', 'Dormant']
    assert np.isclose(result['profiles']['share_pct'].sum(), 100, atol=0.5)
