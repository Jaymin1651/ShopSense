"""User acceptance testing: tasks, questions and how satisfaction is computed.

Satisfaction (the Milestone 4 criterion) is CSAT: the share of testers who
rated their overall satisfaction 4 or 5 out of 5. It is computed over
marketplace administrators and vendors only, as the criterion says.

A result is only *valid* with at least ``MIN_TOTAL`` admin+vendor responses,
including ``MIN_PER_ROLE`` of each role. Below that the status is
"Collecting responses", never a pass.
"""
from __future__ import annotations

import pandas as pd

QUESTIONS = {
    'q_overall': 'Overall, how satisfied are you with ShopSense?',
    'q_ease': 'ShopSense is easy to use.',
    'q_dashboards': 'The dashboards show the information I need for my work.',
    'q_accuracy': 'I trust the numbers shown (sales, stock, forecasts).',
    'q_insights': 'Forecasts, alerts and recommendations would help me make decisions.',
    'q_speed': 'Pages and reports load fast enough.',
    'would_recommend': 'I would recommend ShopSense to other marketplace sellers or managers.',
}
TASKS = {
    'admin': ['Find total revenue and its change on the previous 30 days (Executive dashboard)',
              'Name the top vendor and the top category for the last 90 days',
              'Find which products will run out before restock (Inventory > Alerts)',
              'Check that every system component is OK (System status)',
              'Download the executive PDF report',
              'Find how many customers are at high churn risk (BI dashboard > Customer intelligence)'],
    'vendor': ['Find your rank and score against other vendors (My business)',
               'Find which of your products need reordering and how many units (Inventory > Reorder plan)',
               'Read the demand forecast for one of your products (Inventory > Demand forecast)',
               'Download your Excel report',
               'Find your best-selling category this quarter'],
    'customer': ['Find a product recommended for you and why it was picked',
                 'Place an order and find it in My account'],
}
TARGET = 85.0
MIN_TOTAL = 10
MIN_PER_ROLE = 3


def _top2(series: pd.Series) -> float | None:
    return round(float((series >= 4).mean() * 100), 1) if len(series) else None


def summarise(frame: pd.DataFrame) -> dict:
    """``frame``: one row per response with the QUESTIONS columns, role and task counts."""
    if frame.empty:
        return {'responses': 0, 'status': 'Collecting responses', 'valid': False, 'target_pct': TARGET,
                'by_role': {}, 'questions': [], 'comments': []}
    stakeholders = frame.loc[frame['role'].isin(['admin', 'vendor'])]
    counts = stakeholders['role'].value_counts()
    valid = (len(stakeholders) >= MIN_TOTAL and counts.get('admin', 0) >= MIN_PER_ROLE
             and counts.get('vendor', 0) >= MIN_PER_ROLE)
    csat = _top2(stakeholders['q_overall'])
    by_role = {}
    for role, grp in frame.groupby('role'):
        by_role[role] = {'responses': int(len(grp)), 'satisfaction_pct': _top2(grp['q_overall']),
                         'average_score': round(float(grp[list(QUESTIONS)].mean().mean()), 2),
                         'task_completion_pct': round(float(grp['tasks_completed'].sum() /
                                                            max(grp['tasks_total'].sum(), 1) * 100), 1)}
    questions = [{'key': k, 'question': q, 'agree_pct': _top2(stakeholders[k]),
                  'average': round(float(stakeholders[k].mean()), 2) if len(stakeholders) else None}
                 for k, q in QUESTIONS.items()]
    status = ('Collecting responses' if not valid else 'Passed' if (csat or 0) >= TARGET else 'Not passed')
    comments = frame.loc[frame['comments'].fillna('').str.strip() != '', ['role', 'comments']].tail(20)
    return {
        'responses': int(len(frame)), 'stakeholder_responses': int(len(stakeholders)),
        'admins': int(counts.get('admin', 0)), 'vendors': int(counts.get('vendor', 0)),
        'satisfaction_pct': csat, 'target_pct': TARGET, 'valid': bool(valid), 'status': status,
        'average_agreement_pct': round(float((stakeholders[list(QUESTIONS)] >= 4).mean().mean() * 100), 1)
        if len(stakeholders) else None,
        'task_completion_pct': round(float(stakeholders['tasks_completed'].sum() /
                                           max(stakeholders['tasks_total'].sum(), 1) * 100), 1)
        if len(stakeholders) else None,
        'by_role': by_role, 'questions': questions, 'comments': comments.to_dict('records'),
        'rule': (f'Satisfaction = share of admins and vendors rating overall satisfaction 4 or 5 of 5. Valid with '
                 f'at least {MIN_TOTAL} admin+vendor responses and {MIN_PER_ROLE} of each role.'),
    }
