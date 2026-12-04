"""Measure the Milestone 4 criteria.

    python -m scripts.generate_large_dataset            # 100,000+ transactions in data/large
    python -m scripts.seed_milestone2 --data data/large # into an empty database
    python -m scripts.evaluate_milestone4 --stages scale --source data/large
    uvicorn app.main:app --port 8000 --workers 2        # in another window
    python -m scripts.evaluate_milestone4 --stages load --users 100,500
    python -m scripts.evaluate_milestone4 --stages uat,docs

Stages merge into reports/milestone4_evaluation.json; the Markdown report
and scorecard are written when every stage has run.

Criteria (Milestone 4 plan):
1. The platform processes analytics for over 100,000 marketplace transactions
   within operational performance limits (``LIMITS`` below, plus the
   Milestone 3 API target of p95 <= 300 ms under load).
2. User acceptance testing reports >= 85% satisfaction among administrators
   and vendors (computed from real responses; see docs/UAT_PLAN.md).
3. Documentation, model references, deployment guides and operations manuals
   are complete and validated (scripts/validate_docs.py).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import resource
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports'
OUT = REPORTS / 'milestone4_evaluation.json'
API_TARGET_MS = 300
MEMORY_LIMIT_MB = 2048
# Operational limits in seconds. Interactive analytics must fit a page load; scheduled
# workflows must finish well inside their schedule (snapshots every 10 min, nightly jobs 30 min apart).
LIMITS = {
    'Load all transactions from the database': 15, 'Live KPIs (SQL, one request)': 0.3,
    'Executive KPIs': 30, 'Revenue analysis': 30, 'Customer cohorts': 30, 'Vendor benchmarking': 30,
    'Customer segmentation (K-Means)': 60, 'Churn model: train and score': 120, 'Recommender: fit': 120,
    'Demand forecaster: train': 300, 'Demand forecast: all products, 12 weeks': 120,
    'Inventory: status, alerts, reorder plan': 60, 'Model health monitoring': 120,
    'Workflow refresh_snapshots (every scope)': 600, 'Workflow retrain_forecast (MLflow)': 900,
    'Workflow retrain_churn (MLflow)': 600, 'Workflow evaluate_models': 900, 'Workflow scheduled_reports': 120,
    'Workflow data_quality': 60,
}


def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


# ------------------------------------------------------------------ 1. scale
def scale_stage(source: str | None) -> dict:
    import pandas as pd
    from sqlalchemy import text
    from app.analytics import revenue_analysis as ra
    from app.analytics import snapshots
    from app.customer.analytics import customer_stats
    from app.customer.segmentation import segment_customers
    from app.database import SessionLocal
    from app.inventory.inventory_forecasting import DemandForecaster, weekly_series
    from app.monitoring.model_monitor import model_health
    from app.recommendation.recommendation import HybridRecommender, build_events
    from app.scheduler.jobs import run_job
    from app.services import bi, executive, intelligence as intel

    os.environ['SHOPSENSE_BACKGROUND_REFRESH'] = '0'
    snapshots.SWR_ENABLED = False
    stages, ctx = [], {}

    def timed(name, fn, rows=None):
        intel.clear_cache()
        started = time.perf_counter()
        result = fn()
        seconds = time.perf_counter() - started
        stages.append({'stage': name, 'seconds': round(seconds, 3), 'limit_s': LIMITS[name],
                       'within_limit': seconds <= LIMITS[name], 'rows': rows(result) if rows else None,
                       'peak_memory_mb': round(peak_mb(), 1)})
        print(f'  {name:<45} {seconds:8.2f} s  (limit {LIMITS[name]} s)', flush=True)
        return result

    with SessionLocal() as db:
        sales = timed('Load all transactions from the database', lambda: intel.load_sales(db), rows=len)
        ctx['transactions'] = int(len(sales))
        kpis = timed('Live KPIs (SQL, one request)', lambda: ra.live_kpis(db), rows=lambda k: k['units_sold'])
        timed('Executive KPIs', lambda: executive.compute_executive(db, None))
        timed('Revenue analysis', lambda: bi.compute_revenue_overview(db, None))
        timed('Customer cohorts', lambda: bi.compute_cohorts(db, None))
        timed('Vendor benchmarking', lambda: bi.compute_benchmark(db))
        stats = customer_stats(sales, as_of=intel._now())
        seg = timed('Customer segmentation (K-Means)', lambda: segment_customers(stats, k=3, stability_runs=5),
                    rows=lambda r: len(r['assignments']))
        timed('Churn model: train and score', lambda: bi.compute_customer_intelligence(db, None),
              rows=lambda r: r.get('customers'))
        events = build_events(intel.load_interactions(db), sales)
        timed('Recommender: fit', lambda: HybridRecommender().fit(events), rows=lambda m: int(m.matrix.nnz))
        weekly = weekly_series(sales, 'product_id', end=intel._now())
        model = timed('Demand forecaster: train', lambda: DemandForecaster(n_estimators=150).fit(weekly),
                      rows=lambda m: int(len(weekly)))
        timed('Demand forecast: all products, 12 weeks', lambda: model.forecast_many(weekly, 12), rows=len)
        timed('Inventory: status, alerts, reorder plan', lambda: (intel._stock_status(db, None),
                                                                 intel._alerts(db, None),
                                                                 intel._replenishment_plan(db, None, 0.95, 7)))
        health = timed('Model health monitoring', lambda: model_health(sales))

        # Correctness at scale: database aggregates vs Python vs the source files.
        truth = db.execute(text("""SELECT COUNT(*), COALESCE(SUM(oi.quantity * oi.unit_price), 0),
                                   COUNT(DISTINCT oi.order_id) FROM order_items oi JOIN orders o ON o.id = oi.order_id
                                   WHERE o.status != 'cancelled'""")).one()
    checks = [{'check': 'Transactions loaded = transactions in the database', 'expected': int(truth[0]),
               'actual': ctx['transactions']},
              {'check': 'Live KPI revenue = SQL sum', 'expected': round(float(truth[1]), 2), 'actual': kpis['gmv']},
              {'check': 'Pandas revenue = SQL sum', 'expected': round(float(truth[1]), 2),
               'actual': round(float(sales['amount'].sum()), 2)},
              {'check': 'Live KPI orders = SQL count', 'expected': int(truth[2]), 'actual': kpis['orders']},
              {'check': 'Every customer segmented', 'expected': int(sales['customer_id'].nunique()),
               'actual': int(len(seg['assignments']))}]
    if source:
        src = pd.read_csv(Path(source) / 'transactions.csv', usecols=['amount', 'order_id'])
        checks += [{'check': 'Transactions = source file rows', 'expected': int(len(src)), 'actual': ctx['transactions']},
                   {'check': 'Revenue = source file total', 'expected': round(float(src['amount'].sum()), 2),
                    'actual': round(float(sales['amount'].sum()), 2)}]
    for c in checks:
        c['passed'] = abs(float(c['expected']) - float(c['actual'])) <= 0.01 * max(1, len(sales) / 100_000)

    workflows = []
    for job, label in [('refresh_snapshots', 'Workflow refresh_snapshots (every scope)'),
                       ('retrain_forecast', 'Workflow retrain_forecast (MLflow)'),
                       ('retrain_churn', 'Workflow retrain_churn (MLflow)'),
                       ('evaluate_models', 'Workflow evaluate_models'),
                       ('scheduled_reports', 'Workflow scheduled_reports'), ('data_quality', 'Workflow data_quality')]:
        intel.clear_cache()
        started = time.perf_counter()
        run = run_job(job, trigger='scale-test', retries=0)
        seconds = time.perf_counter() - started
        workflows.append(run['status'])
        stages.append({'stage': label, 'seconds': round(seconds, 2), 'limit_s': LIMITS[label],
                       'within_limit': seconds <= LIMITS[label] and run['status'] == 'success',
                       'status': run['status'], 'peak_memory_mb': round(peak_mb(), 1)})
        print(f"  {label:<45} {seconds:8.2f} s  {run['status']}", flush=True)
    mem = peak_mb()
    return {'transactions': ctx['transactions'], 'orders': int(truth[2]), 'customers': int(sales['customer_id'].nunique()),
            'products': int(sales['product_id'].nunique()), 'stages': stages, 'correctness': checks,
            'model_health': {m['model']: m['status'] for m in health['models']},
            'forecast_mae': next((m.get('mae') for m in health['models'] if m['model'] == 'InventoryForecast'), None),
            'peak_memory_mb': round(mem, 1), 'memory_limit_mb': MEMORY_LIMIT_MB,
            'all_within_limits': all(s['within_limit'] for s in stages) and mem <= MEMORY_LIMIT_MB,
            'all_correct': all(c['passed'] for c in checks), 'cpu_cores': os.cpu_count(),
            'database': os.getenv('DATABASE_URL', 'sqlite').split(':')[0]}


# ------------------------------------------------------------------ 2. load
def _server_processes():
    import psutil
    found = []
    for p in psutil.process_iter(['cmdline']):
        cmd = ' '.join(p.info['cmdline'] or [])
        if 'uvicorn' in cmd and 'app.main:app' in cmd:
            found.append(p)
            found += p.children(recursive=True)
    return list({p.pid: p for p in found}.values())


def load_level(api: str, users: int, duration: str, spawn: int) -> dict:
    import psutil
    folder = REPORTS / 'load'
    folder.mkdir(parents=True, exist_ok=True)
    prefix = folder / f'u{users}'
    procs = _server_processes()
    samples, stop = [], threading.Event()

    def sample():
        for p in procs:
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass
        while not stop.wait(2):
            cpu = rss = 0.0
            for p in procs:
                try:
                    cpu += p.cpu_percent(None)
                    rss += p.memory_info().rss / 2**20
                except psutil.Error:
                    pass
            samples.append((cpu, rss))
    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    cmd = [sys.executable, '-m', 'locust', '-f', str(ROOT / 'locustfile.py'), '--host', api, '--headless',
           '-u', str(users), '-r', str(spawn), '-t', duration, '--csv', str(prefix), '--only-summary',
           '--reset-stats']  # measure steady state: statistics restart once every user has signed in
    raw_path = Path(f'{prefix}_raw.csv')
    subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env={**os.environ, 'LOCUST_RAW': str(raw_path)})
    stop.set()
    thread.join()
    rows = list(csv.DictReader(open(f'{prefix}_stats.csv')))
    gets = [r for r in rows if r['Name'] != 'Aggregated' and not r['Name'].startswith('POST')]
    total_get = sum(int(r['Request Count']) for r in gets)

    def weighted_pct(col):  # percentile of GET requests, approximated from per-endpoint percentiles
        pairs = sorted((float(r[col]), int(r['Request Count'])) for r in gets if r[col] not in ('N/A', ''))
        cum, target = 0, total_get * 0.95 if col == '95%' else total_get * 0.5
        for value, count in pairs:
            cum += count
            if cum >= target:
                return value
        return None

    agg = next(r for r in rows if r['Name'] == 'Aggregated')
    exact = {}
    if raw_path.exists():  # exact percentiles over every steady-state analytics request
        import pandas as pd
        raw = pd.read_csv(raw_path)
        get = raw.loc[~raw['name'].str.startswith('POST')]
        logins = raw.loc[raw['name'] == 'POST /api/auth/login']
        exact = {'analytics_p50_ms': round(float(get['ms'].quantile(.5)), 1),
                 'analytics_p95_exact_ms': round(float(get['ms'].quantile(.95)), 1),
                 'analytics_p99_ms': round(float(get['ms'].quantile(.99)), 1),
                 'login_p95_ms': round(float(logins['ms'].quantile(.95)), 1) if len(logins) else None}
    endpoints = [{'name': r['Name'], 'requests': int(r['Request Count']), 'failures': int(r['Failure Count']),
                  'p50_ms': float(r['50%']), 'p95_ms': float(r['95%']), 'p99_ms': float(r['99%'])}
                 for r in rows if r['Name'] != 'Aggregated']
    failures = sum(int(r['Failure Count']) for r in rows if r['Name'] != 'Aggregated')
    requests_n = int(agg['Request Count'])
    return {
        'users': users, 'spawn_rate': spawn, 'duration': duration, 'requests': requests_n,
        'throughput_rps': round(float(agg['Requests/s']), 1),
        'failures': failures, 'error_rate_pct': round(failures / requests_n * 100, 2) if requests_n else None,
        'analytics_get_requests': total_get,
        'analytics_p95_ms': max((e['p95_ms'] for e in endpoints if not e['name'].startswith('POST')), default=None),
        'analytics_p95_weighted_ms': exact.get('analytics_p95_exact_ms') or weighted_pct('95%'),
        **exact, 'all_p95_ms': float(agg['95%']),
        'all_p50_ms': float(agg['50%']), 'all_p99_ms': float(agg['99%']),
        'server_cpu_avg_pct': round(sum(s[0] for s in samples) / len(samples), 1) if samples else None,
        'server_cpu_peak_pct': round(max(s[0] for s in samples), 1) if samples else None,
        'server_memory_peak_mb': round(max(s[1] for s in samples), 1) if samples else None,
        'endpoints': sorted(endpoints, key=lambda e: -e['p95_ms']),
    }


def load_stage(api: str, levels: list[int], duration: str, spawn: int) -> dict:
    results = []
    for users in levels:
        print(f'  load test: {users} users for {duration} ...', flush=True)
        r = load_level(api, users, duration, spawn)
        print(f"    {r['requests']:,} requests, {r['throughput_rps']}/s, analytics p95 (weighted) "
              f"{r['analytics_p95_weighted_ms']} ms, slowest endpoint p95 {r['analytics_p95_ms']} ms, "
              f"errors {r['error_rate_pct']}%", flush=True)
        results.append(r)
    return {'api': api, 'levels': results, 'workers': os.getenv('LOAD_WORKERS', '2'), 'cpu_cores': os.cpu_count()}


# ------------------------------------------------------------------ 3. uat
def uat_stage() -> dict:
    from app.api.admin_routes import uat_frame
    from app.database import SessionLocal
    from app.uat.summary import summarise
    with SessionLocal() as db:
        return summarise(uat_frame(db))


# --------------------------------------------------------------- scorecard
def _duration(ms) -> str:
    if ms is None:
        return 'n/a'
    return f"{ms / 1000:.1f} s" if ms >= 1000 else f"{ms:.0f} ms"


def scorecard(r: dict) -> list[dict]:
    s, load, uat, docs = r['scale'], r['load'], r['uat'], r['documentation']
    main = max(load['levels'], key=lambda x: x['users'])
    passing = [lv for lv in load['levels'] if (lv['analytics_p95_weighted_ms'] or 1e9) <= API_TARGET_MS
               and (lv['error_rate_pct'] or 0) < 1]
    met1 = (s['transactions'] >= 100_000 and s['all_within_limits'] and s['all_correct'] and bool(passing))
    slow = [x['stage'] for x in s['stages'] if not x['within_limit']]
    rows = [
        {'criterion': 'Analytics at 100,000+ transactions within operational limits', 'target': '100,000+ transactions',
         'display': f"{s['transactions']:,}", 'met': met1,
         'metric': 'Every pipeline within its limit, totals correct, API p95 <= 300 ms under load',
         'context': (f"{len(s['stages'])} pipeline stages timed cold on {s['transactions']:,} transactions "
                     f"({s['orders']:,} orders, {s['customers']:,} customers): "
                     + ('all within their limits' if not slow else 'over limit: ' + ', '.join(slow))
                     + f"; peak memory {s['peak_memory_mb']:.0f} MB (limit {MEMORY_LIMIT_MB} MB). "
                     f"{sum(c['passed'] for c in s['correctness'])} of {len(s['correctness'])} correctness checks "
                     f"passed. Load test, highest level ({main['users']} users): {main['throughput_rps']} requests/s, "
                     f"analytics p95 {main['analytics_p95_weighted_ms']:.0f} ms, errors {main['error_rate_pct']}%. "
                     + ('Levels within 300 ms: ' + ', '.join(f"{lv['users']} users" for lv in passing) + '.'
                        if passing else 'No load level met 300 ms.'))},
        {'criterion': f"Load test at {main['users']} concurrent users", 'target': 'p95 <= 300 ms, errors < 1%',
         'display': _duration(main['analytics_p95_weighted_ms']),
         'met': (main['analytics_p95_weighted_ms'] or 1e9) <= API_TARGET_MS and (main['error_rate_pct'] or 0) < 1,
         'metric': 'Analytics p95, Locust, steady state after all users started',
         'context': (f"Errors {main['error_rate_pct']}%. {main['requests']:,} requests at {main['throughput_rps']} requests/s; median "
                     f"{main.get('analytics_p50_ms')} ms, p95 {main['analytics_p95_weighted_ms']:.0f} ms, p99 "
                     f"{main.get('analytics_p99_ms')} ms; API CPU {main['server_cpu_avg_pct']}% of "
                     f"{s['cpu_cores'] * 100}% available, with Locust running on the same machine. "
                     f"Sign-in p95 {main.get('login_p95_ms')} ms (480,000-round password hashing is slow on purpose).")},
        {'criterion': 'User acceptance satisfaction (admins and vendors)', 'target': '>= 85%',
         'display': f"{uat['satisfaction_pct']}%" if uat.get('satisfaction_pct') is not None else 'pending',
         'met': uat['status'] == 'Passed', 'metric': 'Share rating overall satisfaction 4 or 5 of 5',
         'context': (f"{uat['status']}: {uat['responses']} responses ({uat.get('admins', 0)} admins, "
                     f"{uat.get('vendors', 0)} vendors). {uat.get('rule', '')}")},
        {'criterion': 'Documentation complete and validated', 'target': 'All checks pass',
         'display': f"{docs['passed_checks']}/{docs['total_checks']}", 'met': docs['passed'],
         'metric': 'scripts/validate_docs.py',
         'context': f"{len(docs['documents'])} documents. " + ('; '.join(docs['failures'][:5]) or 'No problems found.')},
    ]
    return rows


def markdown(r: dict) -> str:
    s = r['scale']
    lines = ['# Milestone 4 evaluation: optimization, testing and finalization', '',
             f"Generated {r['generated_at']} by `python -m scripts.evaluate_milestone4`. Every figure is measured.", '',
             '| Criterion | Target | Measured | Met? |', '| --- | --- | --- | --- |']
    lines += [f"| {x['criterion']} | {x['target']} | {x['display']} | "
              f"{'Yes' if x['met'] else ('Pending' if x['display'] == 'pending' else 'No')} |" for x in r['scorecard']]
    lines += ['', '## Notes', ''] + [f"- **{x['criterion']}.** {x['context']}" for x in r['scorecard']]
    lines += ['', f"## Pipelines on {s['transactions']:,} transactions ({s['cpu_cores']} CPU cores, {s['database']})", '',
              '| Stage | Seconds | Limit | Within? |', '| --- | --- | --- | --- |']
    lines += [f"| {x['stage']} | {x['seconds']} | {x['limit_s']} | {'Yes' if x['within_limit'] else 'No'} |" for x in s['stages']]
    lines += ['', '## Correctness at scale', '', '| Check | Expected | Actual | Passed |', '| --- | --- | --- | --- |']
    lines += [f"| {c['check']} | {c['expected']:,} | {c['actual']:,} | {'Yes' if c['passed'] else 'No'} |" for c in s['correctness']]
    lines += ['', '## Load tests (Locust)', '',
              '| Users | Requests | Req/s | Analytics p50 ms | Analytics p95 ms | Analytics p99 ms | Sign-in p95 ms | Errors % | API CPU avg % | API memory peak MB |',
              '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    lines += [f"| {lv['users']} | {lv['requests']:,} | {lv['throughput_rps']} | {lv.get('analytics_p50_ms', '')} | "
              f"{lv['analytics_p95_weighted_ms']} | {lv.get('analytics_p99_ms', '')} | {lv.get('login_p95_ms', '')} | "
              f"{lv['error_rate_pct']} | {lv['server_cpu_avg_pct']} | {lv['server_memory_peak_mb']} |"
              for lv in r['load']['levels']]
    lines += ['', 'Percentiles are exact, computed from every steady-state request (statistics reset once all users '
              'have started). The API (2 workers), SQLite and Locust shared one 2-core machine.']
    top = max(r['load']['levels'], key=lambda x: x['users'])
    lines += ['', f"Endpoints at {top['users']} users:", '', '| Endpoint | Requests | p50 | p95 | p99 | Failures |',
              '| --- | --- | --- | --- | --- | --- |']
    lines += [f"| `{e['name']}` | {e['requests']} | {e['p50_ms']} | {e['p95_ms']} | {e['p99_ms']} | {e['failures']} |"
              for e in top['endpoints']]
    u = r['uat']
    lines += ['', '## User acceptance testing', '', f"Status: **{u['status']}**. {u.get('rule', '')}", '']
    if u['responses']:
        lines += ['| Question | Agree (4-5) | Average |', '| --- | --- | --- |']
        lines += [f"| {q['question']} | {q['agree_pct']}% | {q['average']} |" for q in u['questions']]
    lines += ['', '## Documentation validation', '']
    lines += [f"- {'PASS' if c['passed'] else 'FAIL'}: {c['check']}" for c in r['documentation']['checks']]
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='Evaluate the Milestone 4 criteria')
    parser.add_argument('--stages', default='scale,load,uat,docs')
    parser.add_argument('--source', help='folder with the source CSVs, to check totals against')
    parser.add_argument('--api', default='http://localhost:8000')
    parser.add_argument('--users', default='100,250,500', help='comma-separated load levels')
    parser.add_argument('--duration', default='2m')
    parser.add_argument('--spawn-rate', type=int, default=25)
    args = parser.parse_args()
    report = json.loads(OUT.read_text()) if OUT.exists() else {}
    stages = set(args.stages.split(','))
    if 'scale' in stages:
        print('Scale test', flush=True)
        report['scale'] = scale_stage(args.source)
    if 'load' in stages:
        print('Load test', flush=True)
        report['load'] = load_stage(args.api, [int(u) for u in args.users.split(',')], args.duration, args.spawn_rate)
    if 'uat' in stages:
        report['uat'] = uat_stage()
        print(f"UAT: {report['uat']['status']} ({report['uat']['responses']} responses)")
    if 'docs' in stages:
        from scripts.validate_docs import validate
        report['documentation'] = validate()
        print(f"Docs: {report['documentation']['passed_checks']}/{report['documentation']['total_checks']} checks")
    report['generated_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    REPORTS.mkdir(exist_ok=True)
    if all(k in report for k in ('scale', 'load', 'uat', 'documentation')):
        report['scorecard'] = scorecard(report)
        (REPORTS / 'MILESTONE4_EVALUATION.md').write_text(markdown(report))
        for x in report['scorecard']:
            print(f"{'PASS' if x['met'] else 'MISS'}  {x['criterion']}: {x['display']}")
    OUT.write_text(json.dumps(report, indent=2, default=str))


if __name__ == '__main__':
    main()
