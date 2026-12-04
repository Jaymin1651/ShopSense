"""Generate docs/API_DOCUMENTATION.md from the running FastAPI application.

    python -m scripts.build_api_docs          # write the file
    python -m scripts.build_api_docs --check  # exit 1 if the file is out of date

The reference is built from the routes themselves (paths, methods, roles,
parameters, request bodies, docstrings), so it always matches the code;
scripts/validate_docs.py fails if it is out of date.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from fastapi.routing import APIRoute

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'docs' / 'API_DOCUMENTATION.md'

HEADER = """# ShopSense API reference

ShopSense {version}. This file is generated from the code by `python -m scripts.build_api_docs`; do not edit it by hand.
Interactive documentation with "Try it out" is served by the API at `/docs` (Swagger UI) and `/redoc`.

## Conventions

* **Base URL:** `http://localhost:8000` locally, or your deployed API URL.
* **Authentication:** sign in with `POST /api/auth/login` (`{{"email": ..., "password": ...}}`), then send
  `Authorization: Bearer <access_token>` on every request. Tokens expire after `JWT_EXPIRES_MINUTES` (default 120).
* **Roles:** `admin` sees the whole marketplace; `vendor` sees only its own products, orders and customers (other
  vendors are anonymous); `customer` sees its own orders and recommendations. "Public" needs no token.
* **Errors:** JSON `{{"detail": "..."}}` with 400 (bad input), 401 (no or expired token), 403 (wrong role or someone
  else's data), 404 (not found), 409 (duplicate), 422 (validation; `detail` lists the fields).
* **Analytics freshness:** heavy analytics answers include a `meta` block: `fresh`, `orders_behind`, `computed_at`.
  Live KPIs (`/api/live/kpis`) are always exact.
* **Timing:** every response has a `Server-Timing: app;dur=<ms>` header.

Example:

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \\
  -d '{{"email":"demo.admin@example.com","password":"DemoAdmin123!"}}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s localhost:8000/api/executive -H "Authorization: Bearer $TOKEN"
```

## Endpoints by area

{toc}
"""


def api_routes(app) -> list[APIRoute]:
    """All APIRoutes, including those inside included routers (FastAPI 0.16x wraps them)."""
    found, stack = [], list(app.routes)
    while stack:
        item = stack.pop(0)
        if isinstance(item, APIRoute):
            found.append(item)
        elif hasattr(item, 'original_router'):
            stack.extend(item.original_router.routes)
    return found


def roles_of(route: APIRoute) -> str:
    found: list[str] = []

    def walk(dep):
        call = getattr(dep, 'call', None)
        if call is not None and hasattr(call, 'roles'):
            found.extend(call.roles)
        for sub in dep.dependencies:
            walk(sub)
    walk(route.dependant)
    if found:
        order = ['admin', 'vendor', 'customer']
        return ', '.join(sorted(set(found), key=lambda r: order.index(r) if r in order else 9))
    names = {getattr(d.call, '__name__', '') for d in route.dependant.dependencies}
    return 'Signed in (any role)' if 'current_user' in names else 'Public'


def _type(schema: dict) -> str:
    if 'anyOf' in schema:
        return ' or '.join(_type(s) for s in schema['anyOf'] if s.get('type') != 'null')
    if '$ref' in schema:
        return schema['$ref'].rsplit('/', 1)[-1]
    if schema.get('type') == 'array':
        return f"list of {_type(schema.get('items', {}))}"
    return schema.get('type', 'any')


def build() -> str:
    from app.config import settings
    from app.main import app
    spec = app.openapi()
    schemas = spec.get('components', {}).get('schemas', {})
    groups = defaultdict(list)
    for route in api_routes(app):
        if not route.include_in_schema or route.path not in spec['paths']:
            continue
        for method in sorted(route.methods - {'HEAD', 'OPTIONS'}):
            tag = (route.tags or ['Other'])[0]
            groups[tag].append((route.path, method, route))
    toc = '\n'.join(f"- [{tag}](#{tag.lower().replace(' & ', '--').replace(' ', '-')}) ({len(items)})"
                    for tag, items in groups.items())
    out = [HEADER.format(version=settings.version, toc=toc)]
    for tag, items in groups.items():
        out.append(f'## {tag}\n')
        for path, method, route in sorted(items, key=lambda x: (x[0], x[1])):
            op = spec['paths'][path][method.lower()]
            out.append(f'### `{method} {path}`\n')
            out.append(f'**Access:** {roles_of(route)}  ')
            out.append(f"**Summary:** {op.get('summary', '')}\n")
            doc = (route.description or '').strip()
            if doc:
                out.append(doc.split('\n\n')[0].replace('\n', ' ') + '\n')
            params = op.get('parameters', [])
            if params:
                out.append('| Parameter | In | Type | Required | Default / limits |')
                out.append('| --- | --- | --- | --- | --- |')
                for p in params:
                    sch = p.get('schema', {})
                    limits = ', '.join(f'{k} {sch[k]}' for k in ('minimum', 'maximum', 'pattern') if k in sch)
                    default = f"default {sch['default']}" if 'default' in sch else ''
                    out.append(f"| `{p['name']}` | {p['in']} | {_type(sch)} | {'yes' if p.get('required') else 'no'} | "
                               f"{', '.join(x for x in (default, limits) if x) or '-'} |")
                out.append('')
            body = op.get('requestBody', {}).get('content', {}).get('application/json', {}).get('schema')
            if body:
                name = _type(body)
                fields = schemas.get(name, {}).get('properties', {})
                required = set(schemas.get(name, {}).get('required', []))
                out.append(f'Request body `{name}`:\n')
                out.append('| Field | Type | Required |')
                out.append('| --- | --- | --- |')
                for f, sch in fields.items():
                    out.append(f"| `{f}` | {_type(sch)} | {'yes' if f in required else 'no'} |")
                out.append('')
            codes = ', '.join(sorted(op.get('responses', {})))
            out.append(f'Responses: {codes}\n')
    return '\n'.join(out).rstrip() + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    text = build()
    if args.check:
        ok = TARGET.exists() and TARGET.read_text() == text
        print('API documentation is up to date' if ok else 'API documentation is out of date')
        sys.exit(0 if ok else 1)
    TARGET.write_text(text)
    print(f'Wrote {TARGET.relative_to(ROOT)} ({text.count("### `")} endpoints)')


if __name__ == '__main__':
    main()
