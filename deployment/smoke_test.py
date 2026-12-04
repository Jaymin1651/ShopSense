"""Post-deployment smoke test: is the deployed platform working end to end?

    python -m deployment.smoke_test --api https://YOUR-API --dashboard https://YOUR-DASHBOARD \\
        --email admin@your-company.example --password '...'

Exit code 0 when every check passes, so it can gate a CI/CD pipeline.
"""
from __future__ import annotations

import argparse
import sys
import time

import requests


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--api', default='http://localhost:8000')
    p.add_argument('--dashboard', default='')
    p.add_argument('--email', required=True)
    p.add_argument('--password', required=True)
    a = p.parse_args()
    api, results = a.api.rstrip('/'), []

    def check(name, fn):
        t0 = time.perf_counter()
        try:
            detail = fn()
            ok = True
        except Exception as exc:  # report and continue with the other checks
            ok, detail = False, f'{type(exc).__name__}: {exc}'
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:<32} {(time.perf_counter() - t0) * 1000:7.0f} ms  {detail or ''}")

    def get(path, token=None, status=200):
        r = requests.get(api + path, headers={'Authorization': f'Bearer {token}'} if token else {}, timeout=30)
        assert r.status_code == status, f'{path} returned {r.status_code}'
        return r

    check('API ready (database reachable)', lambda: get('/ready').json()['status'])
    check('API version', lambda: get('/health').json().get('version'))
    check('Swagger documentation', lambda: 'swagger' in get('/docs').text.lower() and '/docs served')
    state = {}

    def login():
        r = requests.post(api + '/api/auth/login', json={'email': a.email, 'password': a.password}, timeout=30)
        assert r.status_code == 200, f'login returned {r.status_code}'
        state['token'] = r.json()['access_token']
        return 'token received'
    check('Admin sign-in', login)
    check('Protected route rejects no token', lambda: get('/api/executive', status=401) and '401 as expected')
    check('System status', lambda: get('/api/system-status', state.get('token')).json()['overall'])
    check('Executive KPIs', lambda: str(get('/api/executive', state.get('token')).json().get('available')))
    check('Live KPIs', lambda: f"{get('/api/live/kpis', state.get('token')).json()['orders']:,} orders")
    if a.dashboard:
        check('Dashboard health', lambda: requests.get(a.dashboard.rstrip('/') + '/_stcore/health', timeout=30).text)
    print(f'{sum(results)}/{len(results)} checks passed')
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
