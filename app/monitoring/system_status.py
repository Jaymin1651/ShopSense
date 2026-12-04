"""System status: real checks behind the admin portal's status panel.

Each component reports ``status`` (OK, Warning, Error or Not configured) and a
``detail`` sentence. Nothing is hard-coded: a component is OK only if its
check passed just now.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.models import OrderItem, WorkflowRun

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_DOCS = ['README.md', 'docs/API_DOCUMENTATION.md', 'docs/ARCHITECTURE.md', 'docs/DEPLOYMENT_GUIDE.md',
                 'docs/OPERATIONS_MANUAL.md', 'docs/MODEL_REFERENCE.md', 'docs/ADMIN_GUIDE.md', 'docs/UAT_PLAN.md']
STARTED = time.time()


def _row(name, status, detail, **extra):
    return {'component': name, 'status': status, 'detail': detail, **extra}


def _ago(ts) -> str:
    if ts is None:
        return 'never'
    ts = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    mins = int((datetime.now(timezone.utc) - ts).total_seconds() // 60)
    return f'{mins} min ago' if mins < 120 else f'{mins // 60} h ago' if mins < 2880 else f'{mins // 1440} days ago'


def check_database(db: Session) -> dict:
    t0 = time.perf_counter()
    db.execute(text('SELECT 1'))
    ms = (time.perf_counter() - t0) * 1000
    lines = db.scalar(select(func.count(OrderItem.id))) or 0
    return _row('Database', 'OK', f'{db.get_bind().dialect.name}, {lines:,} transaction lines, query {ms:.0f} ms',
                transactions=int(lines))


def check_registry() -> dict:
    from app.mlflow_tracking import tracking
    if not tracking.ENABLED:
        return _row('MLflow registry', 'Not configured', 'MLFLOW_ENABLED=0; the API trains models in-process.')
    try:
        reg = tracking.registry_overview()
    except Exception as exc:
        return _row('MLflow registry', 'Error', f'Registry unreachable: {str(exc)[:120]}')
    prod = {m['name']: m['production_version'] for m in reg['models']}
    missing = [n for n in ('InventoryForecast', 'ChurnRisk') if not prod.get(n)]
    if missing:
        return _row('MLflow registry', 'Warning', f"No production version for {', '.join(missing)}. "
                    'Run the retrain workflows.', models=prod)
    return _row('MLflow registry', 'OK', ', '.join(f'{k} v{v}' for k, v in sorted(prod.items())) + ' in production',
                models=prod)


def check_forecast(db: Session) -> dict:
    from app.services import intelligence
    model, weekly = intelligence.forecaster(db)
    if model is None:
        return _row('Forecast model', 'Warning', 'Not enough sales history yet; using 8-week averages.')
    return _row('Forecast model', 'OK', f"{intelligence.forecast_source()}, {weekly['series'].nunique()} products")


def check_recommender(db: Session) -> dict:
    from app.services import intelligence
    model = intelligence.recommender(db)
    if model is None:
        return _row('Recommendation engine', 'Warning', 'No interactions yet; showing newest products.')
    return _row('Recommendation engine', 'OK', f'{len(model.users):,} customers x {len(model.items):,} products')


def check_workflows(db: Session) -> dict:
    from app.scheduler.jobs import JOBS
    since = datetime.now(timezone.utc) - timedelta(days=1)
    failed = db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == 'failed',
                                                                WorkflowRun.started_at >= since)) or 0
    last = dict(db.execute(select(WorkflowRun.job, func.max(WorkflowRun.started_at))
                           .where(WorkflowRun.status == 'success').group_by(WorkflowRun.job)).all())
    never = [j for j in JOBS if j not in last]
    detail = f"{len(JOBS) - len(never)} of {len(JOBS)} jobs have run; last snapshot refresh {_ago(last.get('refresh_snapshots'))}"
    if failed:
        return _row('Workflows', 'Error', f'{failed} failed run(s) in the last 24 h. ' + detail, failed_24h=int(failed))
    if never:
        return _row('Workflows', 'Warning', detail + f". Never run: {', '.join(never)}", failed_24h=0)
    return _row('Workflows', 'OK', detail, failed_24h=0)


def check_snapshots(db: Session) -> dict:
    from app.services import bi
    meta = bi.serve(db, 'revenue_overview', None)['meta']
    behind = meta['orders_behind']
    status = 'OK' if behind <= 50 else 'Warning'
    return _row('Analytics snapshots', status, 'up to date' if meta['fresh'] else f'{behind} orders behind, refreshing')


def check_dashboard() -> dict:
    if not settings.dashboard_url:
        return _row('Dashboard', 'Not configured', 'Set DASHBOARD_URL to let the API check the dashboard.')
    try:
        r = requests.get(settings.dashboard_url.rstrip('/') + '/_stcore/health', timeout=3)
        ok = r.status_code == 200
    except requests.RequestException as exc:
        return _row('Dashboard', 'Error', f'Not reachable: {type(exc).__name__}')
    return _row('Dashboard', 'OK' if ok else 'Error', f'{settings.dashboard_url} answered {r.status_code}')


def check_documentation() -> dict:
    missing = [d for d in REQUIRED_DOCS if not (ROOT / d).exists()]
    report = ROOT / 'reports' / 'milestone4_evaluation.json'
    validated = None
    if report.exists():
        validated = json.loads(report.read_text()).get('documentation', {}).get('passed')
    if missing:
        return _row('Documentation', 'Warning', f"Missing: {', '.join(missing)}")
    note = '; validation passed' if validated else '; run scripts/validate_docs.py to validate' if validated is None else '; validation failed'
    return _row('Documentation', 'OK' if validated is not False else 'Warning',
                f'{len(REQUIRED_DOCS)} documents present{note}')


def system_status(db: Session) -> dict:
    uptime = int(time.time() - STARTED)
    rows = [_row('API', 'OK', f'ShopSense {settings.version}, {settings.environment}, up {uptime // 3600} h '
                               f'{uptime % 3600 // 60} min')]
    for check in (check_database, check_registry, check_forecast, check_recommender, check_workflows,
                  check_snapshots, check_dashboard, check_documentation):
        try:
            rows.append(check(db) if check.__code__.co_argcount else check())
        except Exception as exc:  # one broken check must not hide the others
            rows.append(_row(check.__name__.replace('check_', '').title(), 'Error', f'{type(exc).__name__}: {exc}'[:200]))
    statuses = {r['status'] for r in rows}
    overall = 'Error' if 'Error' in statuses else 'Warning' if 'Warning' in statuses else 'OK'
    return {'overall': overall, 'version': settings.version, 'environment': settings.environment,
            'checked_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'components': rows}
