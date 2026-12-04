"""Milestone 4 results: scale, load, user acceptance and documentation, against the targets."""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import AMBER, MUTED, TEAL, VIOLET, api, apply_style, note, pill, require_user  # noqa: E402

st.set_page_config(page_title='ShopSense | Finalization results', page_icon='🛍️', layout='wide')
apply_style()
require_user('admin', 'vendor')

st.title('Optimization, Testing & Finalization')
r = api('GET', '/api/evaluation/milestone4')
if not r or r.get('available') is False or 'scorecard' not in r:
    st.info('Not measured yet. Run python -m scripts.evaluate_milestone4 (see docs/OPERATIONS_MANUAL.md).')
    st.stop()
note(f"Milestone 4 results, measured by <code>scripts/evaluate_milestone4.py</code>, {r['generated_at']}. "
     'Every figure is computed by the script.')

for row in r['scorecard']:
    with st.container(border=True):
        left, mid, right = st.columns([3, 1, 1])
        left.markdown(f"**{row['criterion']}**  \n<span style='color:{MUTED}'>{row['metric']}</span>",
                      unsafe_allow_html=True)
        mid.metric('Measured', row['display'])
        status = 'Met' if row['met'] else ('Pending' if row['display'] == 'pending' else 'Not met')
        right.markdown(f"<div style='padding-top:.4rem'>Target {row['target']}<br>"
                       + pill(status, TEAL if row['met'] else AMBER) + '</div>', unsafe_allow_html=True)
        st.caption(row['context'])

s = r['scale']
st.subheader(f"Every pipeline on {s['transactions']:,} transactions")
note(f"Each stage timed from a cold start (no caches) on {s['cpu_cores']} CPU cores with {s['database']}. "
     f"Bar = time taken, tick = operational limit. Peak memory {s['peak_memory_mb']:.0f} MB of {s['memory_limit_mb']} MB.")
st_df = pd.DataFrame(s['stages']).iloc[::-1]
fig = go.Figure()
fig.add_bar(x=st_df['seconds'], y=st_df['stage'], orientation='h', name='Seconds',
            marker_color=[TEAL if w else AMBER for w in st_df['within_limit']],
            text=[f'{x:.1f} s' for x in st_df['seconds']], textposition='outside')
fig.add_scatter(x=st_df['limit_s'], y=st_df['stage'], mode='markers', name='Limit',
                marker=dict(symbol='line-ns', size=16, line=dict(width=2.5, color='#1C2433')))
fig.update_layout(height=26 * len(st_df) + 80, xaxis=dict(type='log', title='Seconds (log scale)'), showlegend=False)
st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
st.dataframe(pd.DataFrame(s['correctness']), hide_index=True, width='stretch',
             column_config={'check': 'Correctness check', 'expected': 'Expected', 'actual': 'Measured',
                            'passed': 'Passed'})

st.subheader('Load test (Locust)')
levels = pd.DataFrame(r['load']['levels'])
note('Simulated admins, vendors and shoppers sign in and click through pages every 3-10 s; shoppers place orders. '
     f"API on {r['load']['cpu_cores']} CPU cores, {r['load']['workers']} worker processes.")
fig = go.Figure()
fig.add_bar(x=[f'{u} users' for u in levels['users']], y=levels['analytics_p95_weighted_ms'], name='Analytics p95',
            marker_color=TEAL, text=[f'{v:.0f} ms' for v in levels['analytics_p95_weighted_ms']], textposition='outside')
fig.add_bar(x=[f'{u} users' for u in levels['users']], y=levels['analytics_p95_ms'], name='Slowest endpoint p95',
            marker_color=VIOLET)
fig.add_hline(y=300, line=dict(color=MUTED, dash='dash', width=1), annotation_text='Target 300 ms',
              annotation_font_color=MUTED, annotation_position='top left')
fig.update_layout(barmode='group', height=330, yaxis_title='Milliseconds')
st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
st.dataframe(levels[['users', 'requests', 'throughput_rps', 'analytics_p95_weighted_ms', 'all_p99_ms', 'error_rate_pct',
                     'server_cpu_avg_pct', 'server_memory_peak_mb']], hide_index=True, width='stretch',
             column_config={'users': 'Users', 'requests': 'Requests', 'throughput_rps': 'Requests/s',
                            'analytics_p95_weighted_ms': 'Analytics p95 ms', 'all_p99_ms': 'All p99 ms',
                            'error_rate_pct': 'Errors %', 'server_cpu_avg_pct': 'API CPU avg %',
                            'server_memory_peak_mb': 'API memory MB'})

a, b = st.columns(2)
with a:
    st.subheader('User acceptance')
    u = r['uat']
    st.markdown(pill(u['status'], TEAL if u['status'] == 'Passed' else AMBER), unsafe_allow_html=True)
    st.caption(u.get('rule', ''))
    st.metric('Responses', u['responses'], help=f"{u.get('admins', 0)} admins, {u.get('vendors', 0)} vendors")
with b:
    st.subheader('Documentation validation')
    d = r['documentation']
    for c in d['checks']:
        st.markdown(('✅ ' if c['passed'] else '⚠️ ') + c['check'])
