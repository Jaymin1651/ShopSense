"""Validate the ShopSense documentation against the code.

    python -m scripts.validate_docs     # prints each check, exit 1 on failure

Checks that the required documents exist and are substantial, that the API
reference matches the routes, that every link and every ``python -m`` command
points at something real, and that every setting, workflow, model and
dashboard page is documented where an operator would look for it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = {
    'README.md': ['Quick start', 'Milestone 4'],
    'docs/API_DOCUMENTATION.md': ['Conventions', 'Endpoints by area'],
    'docs/ARCHITECTURE.md': ['Components', 'Data flow', 'Deployment view', 'Folder structure'],
    'docs/DEPLOYMENT_GUIDE.md': ['Environment variables', 'Docker Compose', 'Render', 'Upgrades and rollback',
                                'Backups', 'Smoke test'],
    'docs/OPERATIONS_MANUAL.md': ['Daily', 'Weekly', 'Monthly', 'Runbooks', 'Logs'],
    'docs/MODEL_REFERENCE.md': ['Demand forecaster', 'Customer segmentation', 'Recommender', 'Churn',
                                'Monitoring'],
    'docs/ADMIN_GUIDE.md': ['Roles', 'Vendors', 'Dashboards', 'Workflows', 'Reports'],
    'docs/UAT_PLAN.md': ['Participants', 'Tasks', 'Questionnaire', 'How satisfaction is calculated'],
}
MIN_WORDS = 250


def _check(results, name, passed, detail=''):
    results.append({'check': name, 'passed': bool(passed), 'detail': detail})


def validate() -> dict:
    results = []
    for doc, headings in DOCS.items():
        path = ROOT / doc
        if not path.exists():
            _check(results, f'{doc} exists', False, 'missing')
            continue
        text = path.read_text(encoding='utf-8')
        words = len(text.split())
        missing = [h for h in headings if not re.search(rf'^#+ .*{re.escape(h)}', text, re.M | re.I)]
        _check(results, f'{doc} is complete', words >= MIN_WORDS and not missing,
               f'{words} words' + (f"; missing sections: {', '.join(missing)}" if missing else ''))

    from scripts.build_api_docs import TARGET, api_routes, build
    from app.main import app
    current = TARGET.read_text() if TARGET.exists() else ''
    _check(results, 'API reference matches the code', current == build(),
           'run python -m scripts.build_api_docs' if current != build() else '')
    spec_paths = app.openapi()['paths']
    undocumented = [f'{m} {r.path}' for r in api_routes(app) if r.include_in_schema and r.path in spec_paths
                    for m in r.methods - {'HEAD', 'OPTIONS'} if f'`{m} {r.path}`' not in current]
    _check(results, 'Every API endpoint is documented', not undocumented, ', '.join(undocumented[:5]))

    md_files = [ROOT / 'README.md'] + sorted((ROOT / 'docs').glob('*.md'))
    broken = []
    for md in md_files:
        for target in re.findall(r'\]\(([^)#\s]+)(?:#[^)]*)?\)', md.read_text(encoding='utf-8')):
            if target.startswith(('http://', 'https://', 'mailto:')):
                continue
            if not (md.parent / target).resolve().exists():
                broken.append(f'{md.relative_to(ROOT)} -> {target}')
    _check(results, 'Every link in the documentation resolves', not broken, '; '.join(broken[:5]))

    commands, bad = set(), []
    for md in md_files:
        commands |= set(re.findall(r'python -m ([a-zA-Z_][\w.]*)', md.read_text(encoding='utf-8')))
    for module in sorted(commands):
        if module.split('.')[0] in {'venv', 'pip', 'pytest', 'streamlit', 'uvicorn', 'locust', 'mlflow', 'alembic',
                                    'http'}:
            continue
        base = ROOT / module.replace('.', '/')
        if not (base.with_suffix('.py').exists() or (base / '__main__.py').exists()):
            bad.append(module)
    _check(results, 'Every python -m command exists', not bad, ', '.join(bad))

    deploy = (ROOT / 'docs/DEPLOYMENT_GUIDE.md').read_text() if (ROOT / 'docs/DEPLOYMENT_GUIDE.md').exists() else ''
    env_vars = set()
    for py in (ROOT / 'app').rglob('*.py'):
        env_vars |= set(re.findall(r"os\.getenv\('([A-Z_]+)'", py.read_text(encoding='utf-8')))
    for docker in ROOT.glob('Dockerfile*'):  # settings read by the container start commands
        env_vars |= set(re.findall(r'\$\{([A-Z_]+):-', docker.read_text(encoding='utf-8'))) - {'PORT'}
    undocumented_env = sorted(v for v in env_vars if f'`{v}`' not in deploy)
    _check(results, 'Every environment variable is in the deployment guide', not undocumented_env,
           ', '.join(undocumented_env))

    from app.scheduler.jobs import JOBS
    ops = (ROOT / 'docs/OPERATIONS_MANUAL.md').read_text() if (ROOT / 'docs/OPERATIONS_MANUAL.md').exists() else ''
    missing_jobs = [j for j in JOBS if f'`{j}`' not in ops]
    _check(results, 'Every workflow is in the operations manual', not missing_jobs, ', '.join(missing_jobs))

    ref = (ROOT / 'docs/MODEL_REFERENCE.md').read_text() if (ROOT / 'docs/MODEL_REFERENCE.md').exists() else ''
    models = ['InventoryForecast', 'ChurnRisk', 'K-Means', 'HybridRecommender', 'lift', 'WAPE', 'silhouette',
              'ROC AUC', 'HitRate@10', 'MAE']
    _check(results, 'Every model and metric is in the model reference', all(m in ref for m in models),
           ', '.join(m for m in models if m not in ref))

    guide = (ROOT / 'docs/ADMIN_GUIDE.md').read_text() if (ROOT / 'docs/ADMIN_GUIDE.md').exists() else ''
    ui = (ROOT / 'dashboard/ui.py').read_text()
    menu = ui[ui.index('RESULT_PAGES'):ui.index('def api_live')]  # the sidebar menu only
    labels = re.findall(r"label='([^']+)'", menu) + re.findall(r"\('pages/[^']+', '([^']+)'\)", menu)
    missing_pages = sorted({lbl for lbl in labels if lbl not in guide})
    _check(results, 'Every dashboard page is in the admin guide', not missing_pages, ', '.join(missing_pages))

    failures = [f"{r['check']}: {r['detail']}" for r in results if not r['passed']]
    return {'passed': not failures, 'passed_checks': sum(r['passed'] for r in results), 'total_checks': len(results),
            'checks': results, 'failures': failures, 'documents': list(DOCS)}


def main():
    result = validate()
    for r in result['checks']:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['check']}" + (f"  ({r['detail']})" if r['detail'] else ''))
    print(f"{result['passed_checks']}/{result['total_checks']} checks passed")
    sys.exit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
