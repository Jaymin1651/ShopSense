"""Import acceptance-test answers collected on paper or in an online form.

    python -m scripts.uat_import responses.csv

CSV columns: role (admin, vendor or customer), tester, tasks_completed, tasks_total,
q_overall, q_ease, q_dashboards, q_accuracy, q_insights, q_speed, would_recommend
(each 1-5), comments. A template is in docs/uat_responses_template.csv.
Rows with a missing or out-of-range answer are rejected and listed.
"""
from __future__ import annotations

import sys

import pandas as pd

from app.database import SessionLocal
from app.models import UATResponse
from app.uat.summary import QUESTIONS


def main(path: str):
    frame = pd.read_csv(path)
    needed = ['role', 'tasks_completed', 'tasks_total', *QUESTIONS]
    missing = [c for c in needed if c not in frame]
    if missing:
        raise SystemExit(f'Missing columns: {", ".join(missing)}')
    ok, rejected = [], []
    for i, row in frame.iterrows():
        values = [row[q] for q in QUESTIONS]
        if row['role'] not in ('admin', 'vendor', 'customer') or any(pd.isna(v) or not 1 <= int(v) <= 5 for v in values):
            rejected.append(i + 2)
            continue
        ok.append(UATResponse(role=row['role'], tester=str(row.get('tester', '') or '')[:120], source='import',
                              tasks_completed=int(row['tasks_completed']), tasks_total=int(row['tasks_total']),
                              comments=str(row.get('comments', '') or '')[:2000],
                              **{q: int(row[q]) for q in QUESTIONS}))
    with SessionLocal() as db:
        db.add_all(ok)
        db.commit()
    print(f'Imported {len(ok)} responses' + (f'; rejected CSV lines {rejected}' if rejected else ''))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
