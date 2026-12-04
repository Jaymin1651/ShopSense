"""Milestone 4: executive KPIs, system status, model monitoring, logging, UAT, docs, and an end-to-end journey."""
import pandas as pd
import pytest

from app.monitoring.model_monitor import monitor
from app.uat.summary import summarise

ANSWERS = dict(q_overall=5, q_ease=4, q_dashboards=4, q_accuracy=5, q_insights=4, q_speed=5, would_recommend=4)


def place(client, s, qty=1):
    r = client.post('/api/orders', headers=s['customer'], json={'items': [{'product_id': s['product_id'], 'quantity': qty}]})
    assert r.status_code == 201
    return r.json()


# ------------------------------------------------------------------ units
def test_monitor_rules_are_relative():
    assert monitor(10, baseline_mae=11, accuracy=85) == 'Healthy'
    assert monitor(13, baseline_mae=11, accuracy=85) == 'Watch'       # >10% worse than the 4-week average
    assert monitor(9, baseline_mae=11, accuracy=75) == 'Watch'
    assert monitor(9, baseline_mae=11, accuracy=60) == 'Retraining required'
    assert monitor(221.43) == 'Healthy'                                # plan example with no context


def _frame(rows):
    return pd.DataFrame([{**ANSWERS, 'tasks_completed': 5, 'tasks_total': 5, 'comments': '', **r} for r in rows])


def test_uat_needs_a_valid_sample_before_passing():
    few = summarise(_frame([{'role': 'admin'}, {'role': 'vendor'}]))
    assert few['status'] == 'Collecting responses' and few['satisfaction_pct'] == 100.0 and not few['valid']
    rows = [{'role': 'admin'}] * 4 + [{'role': 'vendor'}] * 6 + [{'role': 'customer', 'q_overall': 1}]
    ok = summarise(_frame(rows))
    assert ok['valid'] and ok['status'] == 'Passed' and ok['satisfaction_pct'] == 100.0  # customers not counted
    low = summarise(_frame([{'role': 'admin', 'q_overall': 3}] * 4 + [{'role': 'vendor'}] * 6))
    assert low['satisfaction_pct'] == 60.0 and low['status'] == 'Not passed'
    assert summarise(pd.DataFrame())['status'] == 'Collecting responses'


# -------------------------------------------------------------------- API
def test_executive_kpis_and_access(client, setup_marketplace):
    s = setup_marketplace
    assert client.get('/api/executive', headers=s['admin']).json()['available'] is False
    place(client, s, 2)
    ex = client.get('/api/executive', headers=s['admin']).json()
    assert ex['available'] and ex['kpis']['gmv']['value'] == 100.0 and ex['kpis']['orders']['value'] == 1
    assert ex['top_vendor']['vendor'] == 'North Gadgets' and ex['highlights'][0].startswith('Revenue in the last 30 days')
    mine = client.get('/api/executive', headers=s['vendor']).json()
    assert mine['top_vendor'] is None and mine['vendors'] == []         # vendors never see other vendors
    assert client.get('/api/executive', headers=s['customer']).status_code == 403
    assert client.get('/executive', headers=s['admin']).status_code == 200   # plan path alias
    pdf = client.get('/api/reports/executive.pdf', headers=s['admin'])
    assert pdf.status_code == 200 and pdf.content[:4] == b'%PDF'


def test_system_status_reports_real_components(client, setup_marketplace):
    s = setup_marketplace
    place(client, s)
    st = client.get('/api/system-status', headers=s['admin']).json()
    names = {c['component']: c for c in st['components']}
    assert {'API', 'Database', 'MLflow registry', 'Forecast model', 'Recommendation engine', 'Workflows',
            'Analytics snapshots', 'Dashboard', 'Documentation'} <= set(names)
    assert names['Database']['status'] == 'OK' and names['Database']['transactions'] == 1
    assert names['MLflow registry']['status'] == 'Not configured'       # MLFLOW_ENABLED=0 in tests
    assert names['Workflows']['status'] == 'Warning'                    # nothing has run yet
    assert st['version'] == '1.0.0' and st['overall'] in {'OK', 'Warning', 'Error'}
    assert client.get('/api/system-status', headers=s['vendor']).status_code == 403
    assert client.get('/system-status').status_code == 401


def test_model_monitoring_and_logs(client, setup_marketplace):
    s = setup_marketplace
    place(client, s)
    health = client.get('/api/monitoring/models', headers=s['admin']).json()
    assert health['models'][0]['model'] == 'InventoryForecast' and health['models'][0]['status'] == 'No data'
    logs = client.get('/api/monitoring/logs', headers=s['admin'], params={'name': 'access.log'})
    assert logs.status_code == 200 and isinstance(logs.json()['lines'], list)
    assert client.get('/api/monitoring/logs', headers=s['admin'], params={'name': '../etc/passwd'}).status_code == 422


def test_uat_feedback_flow(client, setup_marketplace):
    s = setup_marketplace
    tasks = client.get('/api/uat/tasks', headers=s['vendor']).json()
    assert tasks['role'] == 'vendor' and len(tasks['tasks']) == 5 and 'q_overall' in tasks['questions']
    r = client.post('/api/uat/feedback', headers=s['vendor'],
                    json={**ANSWERS, 'tasks_completed': 9, 'tasks_total': 9, 'comments': 'Clear forecasts'})
    assert r.status_code == 201
    assert client.post('/api/uat/feedback', headers=s['admin'], json={**ANSWERS, 'q_overall': 6, 'tasks_completed': 1,
                                                                      'tasks_total': 1}).status_code == 422
    summary = client.get('/api/uat/summary', headers=s['admin']).json()
    assert summary['responses'] == 1 and summary['vendors'] == 1 and summary['status'] == 'Collecting responses'
    assert summary['by_role']['vendor']['task_completion_pct'] == 100.0   # completed capped at the role's 5 tasks
    assert client.get('/api/uat/summary', headers=s['vendor']).status_code == 403


def test_monitor_models_job_runs(client, setup_marketplace):
    from sqlalchemy.orm import Session
    from app.database import get_db
    from app.main import app
    from app.scheduler.jobs import run_job
    s = setup_marketplace
    place(client, s)
    bind = next(app.dependency_overrides[get_db]()).get_bind()
    result = run_job('monitor_models', trigger='test', session_factory=lambda: Session(bind=bind), retries=0)
    assert result['status'] == 'success' and result['metrics']['InventoryForecast'] == 'No data'


# ------------------------------------------------------------ integration
def test_end_to_end_marketplace_journey(client, login):
    """Admin, vendor and customer complete a full cycle; every analytics layer agrees."""
    admin = login('admin@example.com', 'AdminSecret123!')
    reg = client.post('/api/auth/register/vendor', json={'business_name': 'Lake Books', 'owner_name': 'Asha Rao',
                      'email': 'lake@example.com', 'phone': '9999999999', 'category': 'Books', 'password': 'LakeSecret123!'})
    assert reg.status_code == 201
    client.patch(f"/api/vendors/{reg.json()['vendor_id']}/status", params={'status': 'approved'}, headers=admin)
    vendor = login('lake@example.com', 'LakeSecret123!')
    wh = client.post('/api/warehouses', headers=admin, json={'name': 'East Hub', 'location': 'Kolkata'}).json()
    product = client.post('/api/products', headers=vendor, json={'name': 'Atlas', 'category': 'Books', 'price': '25.00',
                          'unit_cost': '15.00', 'quantity': 12, 'warehouse_id': wh['id'], 'lead_time_days': 5}).json()
    client.post('/api/auth/register/customer', json={'email': 'reader@example.com', 'password': 'ReaderSecret123!',
                                                     'full_name': 'Reader One'})
    shopper = login('reader@example.com', 'ReaderSecret123!')
    client.post('/api/customers/interactions', headers=shopper, json={'product_id': product['id'], 'event_type': 'view'})
    order = client.post('/api/orders', headers=shopper, json={'items': [{'product_id': product['id'], 'quantity': 3}]})
    assert order.status_code == 201
    live = client.get('/api/live/kpis', headers=vendor).json()
    ex = client.get('/api/executive', headers=admin).json()
    rev = client.get('/api/analytics/revenue', headers=admin).json()
    assert live['gmv'] == ex['kpis']['gmv']['value'] == rev['total_revenue'] == 75.0
    stock = client.get('/api/inventory/status', headers=vendor).json()[0]
    assert stock['current_stock'] == 9 and stock['warehouse'] == 'East Hub'
    assert client.get('/api/reports/business.xlsx', headers=vendor).status_code == 200
    assert client.get('/api/reports/executive.pdf', headers=vendor).status_code == 200
    assert client.post('/api/uat/feedback', headers=vendor, json={**ANSWERS, 'tasks_completed': 5,
                                                                   'tasks_total': 5}).status_code == 201
    status = {c['component']: c['status'] for c in client.get('/api/system-status', headers=admin).json()['components']}
    assert status['Database'] == 'OK' and status['API'] == 'OK'


# ----------------------------------------------------------------- docs
def test_documentation_is_complete_and_matches_code():
    from scripts.validate_docs import validate
    result = validate()
    assert result['passed'], result['failures']
