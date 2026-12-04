"""Shared dashboard helpers: API client, theme, chart template and page guards."""
import os

import plotly.graph_objects as go
import plotly.io as pio
import requests
import streamlit as st

from session import resolve_user

# API_URL (full URL) wins; API_HOSTPORT is what Render's blueprint provides (internal host:port).
API_URL = (os.getenv('API_URL') or (f"http://{os.environ['API_HOSTPORT']}" if os.getenv('API_HOSTPORT')
                                    else 'http://localhost:8000')).rstrip('/')

INK = '#1C2433'
MUTED = '#5A6478'
SURFACE = '#F3F5F8'
GRID = '#E3E7EE'
TEAL = '#0E7C7B'      # healthy stock, primary
AMBER = '#B7791F'     # at or below reorder level
RED = '#B42318'       # out of stock / runs out within lead time
VIOLET = '#5B4BC4'    # forecast values only
STATUS_COLORS = {'Available': TEAL, 'Low stock': AMBER, 'Out of stock': RED,
                 'warning': AMBER, 'critical': RED}
SEGMENT_COLORS = [TEAL, '#3B7EA1', '#8A94A6', AMBER, '#7A5C9E', RED]
# Fixed colour per segment name, ordered from most to least valuable.
SEGMENT_COLOR = {'Champions': TEAL, 'High value': TEAL, 'Loyal': '#3B7EA1', 'Regular': '#3B7EA1',
                 'Promising': '#7A5C9E', 'Occasional': '#7A5C9E', 'Needs attention': AMBER, 'At risk': RED,
                 'Low engagement': '#8A94A6', 'Dormant': '#8A94A6'}
FONT = '"IBM Plex Sans", "Source Sans 3", "Source Sans Pro", -apple-system, "Segoe UI", Roboto, sans-serif'

CSS = f'''<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap');
html, body, [class*="css"], .stMarkdown, .stDataFrame, button, input, textarea, select {{
  font-family: {FONT};
}}
.block-container {{padding-top: 2rem; max-width: 1240px;}}
h1 {{font-weight: 600; letter-spacing: -0.02em; font-size: 2rem;}}
h2, h3 {{font-weight: 600; letter-spacing: -0.01em;}}
[data-testid="stMetric"] {{padding: 2px 0 10px; border-bottom: 1px solid {GRID};}}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{font-family: {FONT}; font-variant-numeric: tabular-nums;
  font-weight: 600; font-size: 1.9rem;}}
[data-testid="stMetricLabel"] p {{color: {MUTED};}}
[data-testid="stDataFrame"] {{font-variant-numeric: tabular-nums;}}
.ss-note {{color: {MUTED}; font-size: .9rem; max-width: 72ch; margin: -.25rem 0 1rem;}}
.ss-pill {{display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: .8rem;
          font-weight: 500; color: #fff; margin-right: 6px;}}
.ss-rec {{padding: 12px 0; border-bottom: 1px solid {GRID};}}
.ss-rec b {{font-weight: 600;}}
.ss-rec span {{color: {MUTED}; font-size: .9rem;}}
@media (prefers-reduced-motion: reduce) {{ * {{transition: none !important; animation: none !important;}} }}
</style>'''

pio.templates['shopsense'] = go.layout.Template(layout=dict(
    font=dict(family=FONT, color=INK, size=13),
    colorway=[TEAL, VIOLET, AMBER, '#3B7EA1', RED, '#8A94A6'],
    paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
    xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID),
    yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID),
    margin=dict(l=10, r=10, t=30, b=40), hoverlabel=dict(font_family=FONT),
    legend=dict(orientation='h', yanchor='bottom', y=1.02, x=0, title_text=''),
))
pio.templates.default = 'plotly_white+shopsense'


def apply_style():
    st.markdown(CSS, unsafe_allow_html=True)


def note(text: str):
    st.markdown(f'<p class="ss-note">{text}</p>', unsafe_allow_html=True)


def pill(label: str, color: str) -> str:
    return f'<span class="ss-pill" style="background:{color}">{label}</span>'


@st.cache_data(ttl=30, show_spinner=False)
def _cached_get(url: str, token: str | None, params_key: tuple):
    """Short-lived cache for GET requests so widget changes rerun the page quickly."""
    return _request('GET', url, token, params=dict(params_key) or None)


def _request(method, url, token, **kwargs):
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    try:
        r = requests.request(method, url, headers=headers, timeout=60, **kwargs)
    except requests.RequestException as exc:
        return 'down', str(exc)
    if r.status_code >= 400:
        try:
            detail = r.json().get('detail', r.text)
            if isinstance(detail, list):
                detail = '; '.join(str(d.get('msg', d)) for d in detail)
        except ValueError:
            detail = r.text
        return 'error', f'{r.status_code}: {detail}'
    content_type = r.headers.get('content-type', '')
    if content_type.startswith('text/csv'):
        return 'ok', r.text
    if content_type.startswith(('application/pdf', 'application/vnd.openxmlformats')):
        return 'ok', r.content
    return 'ok', r.json()


def api(method, path, quiet=False, **kwargs):
    """Call the ShopSense API with the signed-in token; show errors inline.

    GET answers are cached for 30 seconds per user; any write clears the cache
    so the page shows the change straight away.
    """
    token = st.session_state.get('token')
    url = f'{API_URL}{path}'
    if method == 'GET' and set(kwargs) <= {'params'}:
        params = kwargs.get('params') or {}
        status, payload = _cached_get(url, token, tuple(sorted(params.items())))
    else:
        status, payload = _request(method, url, token, **kwargs)
        if status == 'ok':
            _cached_get.clear()
    if status == 'ok':
        return payload
    if not quiet:
        if status == 'down':
            st.error(f'The API at {API_URL} is not reachable ({payload}). Start it with `uvicorn app.main:app`.')
        else:
            st.error(payload)
    return None


def currency(value):
    return f'${float(value):,.2f}'  # Demo currency only; no conversion.


def currency_short(value):
    """Compact money for headline numbers so large totals fit their column."""
    v = float(value)
    if abs(v) >= 1_000_000:
        return f'${v / 1_000_000:,.2f}M'
    if abs(v) >= 10_000:
        return f'${v / 1_000:,.0f}k'
    return currency(v)


def require_user(*roles):
    """Return the signed-in user for a sub-page, or stop with directions."""
    user = resolve_user(st.session_state, lambda: api('GET', '/api/auth/me', quiet=True))
    if not user:
        nav(None)
        st.info('Sign in on the main ShopSense page to see this page.')
        st.page_link('dashboard.py', label='Go to sign in')
        st.stop()
    nav(user)
    if roles and user['role'] not in roles:
        st.info(f"This page is for {' and '.join(roles)} accounts. You are signed in as a {user['role']}.")
        st.stop()
    return user


RESULT_PAGES = [  # named after what each milestone delivered
    ('pages/5_Inventory_Intelligence_Results.py', 'Inventory Intelligence & Customer Analytics'),
    ('pages/10_Advanced_Analytics_Results.py', 'Advanced Analytics, APIs & Reporting'),
    ('pages/14_Finalization_Results.py', 'Optimization, Testing & Finalization'),
]


def nav(user):
    """One sidebar menu for every page, labelled for people rather than file names."""
    role = user['role'] if user else None
    with st.sidebar:
        st.markdown('### ShopSense')
        st.page_link('dashboard.py', label='Shop' if role == 'customer' else 'Overview')
        if role in ('admin', 'vendor'):
            st.page_link('pages/11_Executive_Dashboard.py', label='Executive dashboard')
        if role == 'admin':
            st.page_link('pages/6_Admin_Dashboard.py', label='BI dashboard')
        elif role == 'vendor':
            st.page_link('pages/7_Vendor_Dashboard.py', label='My business')
        elif role == 'customer':
            st.page_link('pages/8_Customer_Dashboard.py', label='My account')
            st.page_link('pages/4_Recommendations.py', label='Picked for you')
        if role in ('admin', 'vendor'):
            st.page_link('pages/2_Inventory_Intelligence.py', label='Inventory')
            st.page_link('pages/3_Customer_Analytics.py', label='Customers')
            st.page_link('pages/4_Recommendations.py', label='Recommendations')
        if role == 'admin':
            st.page_link('pages/9_Models_and_Workflows.py', label='Models & workflows')
            st.page_link('pages/12_System_Status.py', label='System status')
        if role:
            st.page_link('pages/13_Acceptance_Testing.py', label='Acceptance testing')
        if role in ('admin', 'vendor'):
            st.caption('Results by milestone')
            for page, label in RESULT_PAGES:
                st.page_link(page, label=label)
        st.page_link('pages/1_Historical_Analytics.py', label='Historical data (Olist)')


def api_live(path, params=None):
    """Uncached GET for real-time panels. Returns None quietly on errors."""
    status, payload = _request('GET', f'{API_URL}{path}', st.session_state.get('token'), params=params)
    return payload if status == 'ok' else None


def download(path) -> bytes | None:
    """Fetch a file (Excel/PDF) for a download button."""
    status, payload = _request('GET', f'{API_URL}{path}', st.session_state.get('token'))
    return payload if status == 'ok' and isinstance(payload, (bytes, bytearray)) else None
