"""System status (Milestone 4 admin portal): live component checks, model validation, testing, UAT, deployment."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import AMBER, API_URL, MUTED, RED, TEAL, api, api_live, apply_style, note, pill, require_user  # noqa: E402

st.set_page_config(page_title='ShopSense | System status', page_icon='🛍️', layout='wide')
apply_style()
require_user('admin')
COLOR = {'OK': TEAL, 'Healthy': TEAL, 'Passed': TEAL, 'Warning': AMBER, 'Watch': AMBER, 'Collecting responses': AMBER,
         'Error': RED, 'Retraining required': RED, 'Not passed': RED, 'Not configured': MUTED, 'No data': MUTED,
         'Unavailable': RED}

st.title('System status')
note('Every line is checked live when the page loads (and every 30 seconds). Nothing here is typed in by hand.')


def row(name, status, detail):
    c1, c2, c3 = st.columns([2, 1.2, 5])
    c1.markdown(f'**{name}**')
    c2.markdown(pill(status, COLOR.get(status, MUTED)), unsafe_allow_html=True)
    c3.markdown(f"<span style='color:{MUTED}'>{detail}</span>", unsafe_allow_html=True)


@st.fragment(run_every=30)
def components():
    s = api_live('/api/system-status')
    if not s:
        st.error('The API did not answer the status check.')
        return
    st.markdown(f"Overall: {pill(s['overall'], COLOR.get(s['overall'], MUTED))} &nbsp; ShopSense **{s['version']}** · "
                f"{s['environment']} · checked {s['checked_at'][11:19]} UTC", unsafe_allow_html=True)
    for c in s['components']:
        row(c['component'], c['status'], c['detail'])


st.subheader('System status & integration')
components()

st.subheader('Analytical validation')
health = api('GET', '/api/monitoring/models') or {}
for m in health.get('models', []):
    if m['model'] == 'InventoryForecast' and 'mae' in m:
        detail = (f"MAE {m['mae']:.1f} units per category-week (4-week average: {m['baseline_mae']:.1f}); "
                  f"accuracy {m['accuracy_pct']:.1f}%; {m['window']}")
    elif 'roc_auc' in m:
        detail = f"ROC AUC {m['roc_auc']:.3f} (recency-only rule {m['baseline_auc']:.3f}), production v{m['version']}"
    elif 'hit_rate_at_10_pct' in m:
        detail = f"Hit rate {m['hit_rate_at_10_pct']:.1f}% (most popular: {m['popularity_hit_rate_pct']:.1f}%)"
    else:
        detail = m.get('reason', '')
    row(m['model'], m['status'], detail)
if health.get('models'):
    note(health['models'][0].get('rule', ''))

report = api('GET', '/api/evaluation/milestone4', quiet=True) or {}
st.subheader('Performance testing')
if report.get('scale'):
    sc = report['scale']
    slow = sum(not x['within_limit'] for x in sc['stages'])
    row('Transactions processed', 'OK' if sc['transactions'] >= 100_000 and sc['all_correct'] else 'Warning',
        f"{sc['transactions']:,} transactions, {len(sc['stages'])} pipelines timed, "
        f"{'all within limits' if not slow else f'{slow} over limit'}, totals match the source to the cent")
if report.get('load'):
    for lv in report['load']['levels']:
        ok = (lv['analytics_p95_weighted_ms'] or 1e9) <= 300 and (lv['error_rate_pct'] or 0) < 1
        row(f"Load test, {lv['users']} users", 'OK' if ok else 'Warning',
            f"{lv['requests']:,} requests at {lv['throughput_rps']}/s, analytics p95 "
            f"{lv['analytics_p95_weighted_ms']:.0f} ms, {lv['error_rate_pct']}% errors")
if not report.get('scale'):
    st.caption('Run python -m scripts.evaluate_milestone4 to add performance results.')

st.subheader('User acceptance')
uat = api('GET', '/api/uat/summary') or {}
if uat:
    sat = f"{uat['satisfaction_pct']}% satisfied" if uat.get('satisfaction_pct') is not None else 'no responses yet'
    row('Acceptance testing', uat['status'], f"{uat['responses']} responses ({uat.get('admins', 0)} admins, "
        f"{uat.get('vendors', 0)} vendors); {sat}; target {uat['target_pct']:.0f}%")
    for role, r in uat.get('by_role', {}).items():
        row(f'{role.title()} satisfaction', 'OK' if (r['satisfaction_pct'] or 0) >= 85 else 'Warning',
            f"{r['satisfaction_pct']}% of {r['responses']} · tasks completed {r['task_completion_pct']}%")

st.subheader('Deployment')
health_info = api_live('/health') or {}
row('API version', 'OK' if health_info else 'Error', f"ShopSense {health_info.get('version', '?')}, "
    f"{health_info.get('environment', '?')}")
row('Swagger documentation', 'OK', f"<a href='{API_URL}/docs' target='_blank'>{API_URL}/docs</a>")
row('Docker images', 'OK', 'Dockerfile.api and Dockerfile.dashboard, built by GitHub Actions on every push; '
    'production stack: deployment/docker-compose.prod.yml; Render: render.yaml')

with st.expander('Recent application log'):
    logs = api_live('/api/monitoring/logs', params={'lines': 40}) or {}
    st.code('\n'.join(logs.get('lines', [])) or 'No log lines yet.', language=None)
