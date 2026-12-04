"""Executive dashboard (Milestone 4): the business in one screen, with highlights, risks and a board-pack PDF."""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui import (AMBER, MUTED, TEAL, VIOLET, api, apply_style, currency, currency_short,  # noqa: E402
                download, note, require_user)

st.set_page_config(page_title='ShopSense | Executive', page_icon='🛍️', layout='wide')
apply_style()
user = require_user('admin', 'vendor')

st.title('Executive dashboard')
data = api('GET', '/api/executive')
if not data or not data.get('available'):
    st.info((data or {}).get('reason', 'No orders yet. Load demo data with `python -m scripts.seed_milestone2`.'))
    st.stop()
note(f"The last {data['period_days']} days compared with the {data['period_days']} days before, as of "
     f"{data['as_of']}." + ('' if user['role'] == 'admin' else ' Your products only.'))

k = data['kpis']
cols = st.columns(5)
for col, (key, label, fmt) in zip(cols, [('gmv', 'Revenue', currency_short), ('orders', 'Orders', lambda v: f'{v:,}'),
                                         ('aov', 'Avg order value', currency),
                                         ('active_customers', 'Active customers', lambda v: f'{v:,}'),
                                         ('new_customers', 'New customers', lambda v: f'{v:,}')]):
    ch = k[key]['change_pct']
    col.metric(label, fmt(k[key]['value']), f'{ch:+.1f}%' if ch is not None else None,
               help=f"Previous {data['period_days']} days: {fmt(k[key]['previous'])}")

left, right = st.columns([3, 2])
with left:
    st.subheader('Highlights')
    for line in data['highlights']:
        st.markdown(f"<div class='ss-rec'>{line}</div>", unsafe_allow_html=True)
with right:
    st.subheader('Risks')
    r = data['risks']
    a, b = st.columns(2)
    a.metric('Sales at risk from stock-outs', currency_short(r['stockouts']['revenue_at_risk']),
             help=f"{r['stockouts']['products']} products will sell out before a new delivery can arrive.")
    if r['churn']:
        b.metric('Customers at high churn risk', f"{r['churn']['high_risk_customers']:,}",
                 help=f"Their lifetime spend: {currency(r['churn']['spend_at_risk'])}")
    if r['vendor_concentration_pct'] is not None:
        a.metric('Largest vendor share', f"{r['vendor_concentration_pct']}%",
                 help='Share of 90-day sales from the top vendor. High = dependence on one seller.')
    b.metric('Forecast demand, next 4 weeks', currency_short(data['forecast_4w_value']),
             help='Forecast units x current price, from the production forecast model.')

st.subheader('Revenue and forecast')
monthly = pd.DataFrame(data['monthly'])
fc = pd.DataFrame(data['forecast_4w'])
fig = go.Figure()
partial = monthly.get('partial', pd.Series(False, index=monthly.index)).fillna(False)
fig.add_bar(x=monthly['period'], y=monthly['gmv'], name='Revenue by month',
            marker_color=['#9FCFCE' if p else TEAL for p in partial])
if not fc.empty:
    fig.add_bar(x=['Next 4 weeks'], y=[fc['value'].sum()], name='Forecast demand value', marker_color=VIOLET)
fig.update_layout(height=320, yaxis_title='Revenue', bargap=0.25)
st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
note('Lighter bar: current month so far. Violet: what the next 4 weeks of forecast demand is worth at current prices.')

c1, c2 = st.columns(2)
with c1:
    if data['vendors']:
        st.subheader('Vendor performance, 90 days')
        v = pd.DataFrame(data['vendors'])
        fig = go.Figure(go.Bar(x=v['gmv_90d'], y=v['vendor'], orientation='h', marker_color=TEAL,
                               text=[f'{s}%' for s in v['share_pct']], textposition='outside',
                               hovertemplate='%{x:$,.0f}<extra></extra>'))
        fig.update_layout(height=280, yaxis=dict(autorange='reversed'), xaxis_title='Revenue')
        st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
with c2:
    st.subheader('Categories, 90 days')
    c = pd.DataFrame(data['categories']).head(8)
    colors = [MUTED if g is None else TEAL if g >= 0 else AMBER for g in c['growth_pct']]
    fig = go.Figure(go.Bar(x=c['gmv_90d'], y=c['category'], orientation='h', marker_color=colors,
                           text=['' if g is None else f'{g:+.0f}%' for g in c['growth_pct']], textposition='outside',
                           hovertemplate='%{x:$,.0f}<extra></extra>'))
    fig.update_layout(height=280, yaxis=dict(autorange='reversed'), xaxis_title='Revenue')
    st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
    note('Label: growth on the 90 days before. Amber = shrinking.')

if r['stockouts'].get('top'):
    st.subheader('Stock-outs costing the most')
    st.dataframe(pd.DataFrame(r['stockouts']['top']), hide_index=True, width='stretch',
                 column_config={'product_id': None, 'name': 'Product', 'current_stock': 'In stock',
                                'lead_time_days': 'Days to restock',
                                'lost': st.column_config.NumberColumn('Sales at risk', format='$%.0f')})

st.subheader('Executive report')
note('One page for the board: these numbers, highlights, risks' + (' and model health.' if user['role'] == 'admin' else '.'))
if st.button('Prepare executive PDF'):
    st.session_state['exec_pdf'] = download('/api/reports/executive.pdf')
if st.session_state.get('exec_pdf'):
    st.download_button('Download executive PDF', st.session_state['exec_pdf'], 'shopsense-executive.pdf',
                       mime='application/pdf')
