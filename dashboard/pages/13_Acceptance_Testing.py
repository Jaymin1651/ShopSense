"""User acceptance testing (Milestone 4): tasks, questionnaire and, for admins, the live results."""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import AMBER, MUTED, TEAL, api, apply_style, note, pill, require_user  # noqa: E402

st.set_page_config(page_title='ShopSense | Acceptance testing', page_icon='🛍️', layout='wide')
apply_style()
user = require_user()
SCALE = {1: '1 · Strongly disagree', 2: '2 · Disagree', 3: '3 · Neutral', 4: '4 · Agree', 5: '5 · Strongly agree'}

st.title('Acceptance testing')
info = api('GET', '/api/uat/tasks') or {'tasks': [], 'questions': {}}
form_tab, results_tab = st.tabs(['Give feedback', 'Results'] if user['role'] == 'admin' else ['Give feedback', ' '])

with form_tab:
    note('Try each task below in ShopSense, then answer the questions. It takes about 10 minutes. '
         'Your answers decide whether the platform is accepted, so please be honest.')
    with st.form('uat', clear_on_submit=True):
        st.markdown(f"**Tasks for a {user['role']}** · tick the ones you completed")
        done = [st.checkbox(t, key=f'task_{i}') for i, t in enumerate(info['tasks'])]
        st.markdown('**Questions**')
        answers = {}
        for key, question in info['questions'].items():
            if key == 'q_overall':
                answers[key] = st.select_slider(question, options=[1, 2, 3, 4, 5], value=3,
                                                format_func=lambda v: {1: '1 · Very dissatisfied', 2: '2 · Dissatisfied',
                                                                       3: '3 · Neutral', 4: '4 · Satisfied',
                                                                       5: '5 · Very satisfied'}[v])
            else:
                answers[key] = st.select_slider(question, options=[1, 2, 3, 4, 5], value=3, format_func=SCALE.get)
        tester = st.text_input('Your name (optional)')
        comments = st.text_area('What worked well, and what should change?')
        if st.form_submit_button('Submit feedback', type='primary'):
            sent = api('POST', '/api/uat/feedback', json={'tester': tester, 'tasks_completed': sum(done),
                                                          'tasks_total': len(info['tasks']), 'comments': comments,
                                                          **answers})
            if sent:
                st.success('Thank you. Your feedback was saved.')

if user['role'] == 'admin':
    with results_tab:
        s = api('GET', '/api/uat/summary') or {}
        if not s or not s['responses']:
            st.info('No responses yet. Share the dashboard with marketplace admins and vendors and ask them to '
                    'complete this page (see docs/UAT_PLAN.md). Paper or online-form answers can be imported with '
                    'python -m scripts.uat_import FILE.csv')
        else:
            color = TEAL if s['status'] == 'Passed' else AMBER
            st.markdown(f"Status {pill(s['status'], color)}", unsafe_allow_html=True)
            c = st.columns(4)
            c[0].metric('Satisfaction (admins + vendors)', f"{s['satisfaction_pct']}%" if s['satisfaction_pct']
                        is not None else '—', help=s['rule'])
            c[1].metric('Responses', s['responses'], help=f"{s['admins']} admins, {s['vendors']} vendors")
            c[2].metric('Tasks completed', f"{s['task_completion_pct']}%" if s['task_completion_pct'] is not None else '—')
            c[3].metric('Target', f"{s['target_pct']:.0f}%")
            note(s['rule'])
            q = pd.DataFrame(s['questions']).dropna(subset=['agree_pct'])
            if not q.empty:
                fig = go.Figure(go.Bar(x=q['agree_pct'], y=q['question'], orientation='h',
                                       marker_color=[TEAL if v >= 85 else AMBER for v in q['agree_pct']],
                                       text=[f'{v:.0f}%' for v in q['agree_pct']], textposition='outside'))
                fig.add_vline(x=85, line=dict(color=MUTED, dash='dash', width=1))
                fig.update_layout(height=320, xaxis=dict(range=[0, 108], title='Agree or satisfied (4-5 of 5)'),
                                  yaxis=dict(autorange='reversed'))
                st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
            st.dataframe(pd.DataFrame([{'role': r, **v} for r, v in s['by_role'].items()]), hide_index=True,
                         width='stretch')
            if s['comments']:
                st.markdown('**Comments**')
                for cmt in s['comments']:
                    st.markdown(f"<div class='ss-rec'><span>{cmt['role']}</span><br>{cmt['comments']}</div>",
                                unsafe_allow_html=True)
