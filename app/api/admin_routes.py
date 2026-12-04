"""Milestone 4: system status, executive KPIs, model monitoring, logs and user acceptance testing."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import admin, scope, staff, with_meta
from app.database import get_db
from app.models import UATResponse, User
from app.monitoring.logger import log, tail
from app.monitoring.system_status import system_status
from app.security import require_roles
from app.services import bi
from app.uat.summary import QUESTIONS, TASKS, summarise

router = APIRouter(tags=['Administration & Executive'])
EVAL_PATH = Path(__file__).resolve().parents[2] / 'reports' / 'milestone4_evaluation.json'
anyone = require_roles('admin', 'vendor', 'customer')


@router.get('/api/system-status')
def status(db: Session = Depends(get_db), _: User = Depends(admin)):
    """Live health of every component: API, database, MLflow, models, workflows, snapshots, dashboard, docs."""
    return system_status(db)


@router.get('/api/executive')
def executive(db: Session = Depends(get_db), user: User = Depends(staff)):
    """Executive KPIs vs the previous 30 days, top performers, risks, 4-week forecast value and highlights."""
    return with_meta(bi.serve(db, 'executive', scope(user)))


@router.get('/api/monitoring/models')
def model_monitoring(db: Session = Depends(get_db), _: User = Depends(admin)):
    """Forecast MAE and accuracy on recent weeks, churn and recommender quality, with a health status per model."""
    return with_meta(bi.serve(db, 'model_health', None))


@router.get('/api/monitoring/logs')
def logs(name: str = Query(default='shopsense.log', pattern='^(shopsense|access)\\.log$'),
         lines: int = Query(default=50, ge=1, le=500), _: User = Depends(admin)):
    """Last lines of the application or access log."""
    return {'file': name, 'lines': tail(name, lines)}


class Feedback(BaseModel):
    tester: str = Field(default='', max_length=120)
    tasks_completed: int = Field(ge=0, le=20)
    tasks_total: int = Field(ge=0, le=20)
    q_overall: int = Field(ge=1, le=5)
    q_ease: int = Field(ge=1, le=5)
    q_dashboards: int = Field(ge=1, le=5)
    q_accuracy: int = Field(ge=1, le=5)
    q_insights: int = Field(ge=1, le=5)
    q_speed: int = Field(ge=1, le=5)
    would_recommend: int = Field(ge=1, le=5)
    comments: str = Field(default='', max_length=2000)


@router.get('/api/uat/tasks')
def uat_tasks(user: User = Depends(anyone)):
    """The acceptance-test tasks for the signed-in user's role, and the questionnaire."""
    return {'role': user.role, 'tasks': TASKS.get(user.role, []), 'questions': QUESTIONS}


@router.post('/api/uat/feedback', status_code=201)
def submit_feedback(payload: Feedback, db: Session = Depends(get_db), user: User = Depends(anyone)):
    """Store one completed acceptance-test questionnaire for the signed-in user."""
    total = len(TASKS.get(user.role, []))
    row = UATResponse(user_id=user.id, role=user.role, source='in_app', **payload.model_dump(exclude={'tasks_total'}),
                      tasks_total=total or payload.tasks_total)
    row.tasks_completed = min(row.tasks_completed, row.tasks_total)
    db.add(row)
    db.commit()
    log('uat_feedback', role=user.role, overall=payload.q_overall)
    return {'id': row.id, 'thank_you': True}


def uat_frame(db: Session) -> pd.DataFrame:
    rows = db.scalars(select(UATResponse)).all()
    cols = ['role', 'tasks_completed', 'tasks_total', 'comments', *QUESTIONS]
    return pd.DataFrame([{c: getattr(r, c) for c in cols} for r in rows], columns=cols)


@router.get('/api/uat/summary')
def uat_summary(db: Session = Depends(get_db), _: User = Depends(admin)):
    """Satisfaction among admins and vendors, per question and per role, computed from stored responses."""
    return summarise(uat_frame(db))


@router.get('/api/reports/executive.pdf')
def executive_pdf(db: Session = Depends(get_db), user: User = Depends(staff)):
    """One-page executive report (board pack)."""
    from app.reports.executive_report import build_executive_pdf
    vid = scope(user)
    data = bi.serve(db, 'executive', vid)['data']
    health = bi.serve(db, 'model_health', None)['data'] if user.role == 'admin' else None
    pdf = build_executive_pdf(data, health, 'Whole marketplace' if vid is None else f'Vendor #{vid}')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d')
    return Response(pdf, media_type='application/pdf',
                    headers={'Content-Disposition': f'attachment; filename="shopsense-executive-{stamp}.pdf"'})


@router.get('/api/evaluation/milestone4')
def milestone4_report(_: User = Depends(staff)):
    """Latest result of scripts/evaluate_milestone4.py."""
    if not EVAL_PATH.exists():
        return {'available': False, 'reason': 'Run python -m scripts.evaluate_milestone4 to create the report.'}
    return json.loads(EVAL_PATH.read_text())


# Paths used in the Milestone 4 plan, same handlers and permissions.
router.add_api_route('/system-status', status, methods=['GET'], tags=['Administration & Executive'],
                     summary='System status (plan path)')
router.add_api_route('/executive', executive, methods=['GET'], tags=['Administration & Executive'],
                     summary='Executive KPIs (plan path)')
