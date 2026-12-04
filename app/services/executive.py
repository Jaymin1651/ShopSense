"""Executive KPIs and highlights (Milestone 4, plan steps 5-6).

Everything is computed with vectorised pandas over the live order lines (no
per-row Python loops), so it scales to 100,000+ transactions; it is served
through the analytics snapshot layer like the other heavy panels.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.services import intelligence as intel

DAYS = 30


def _pct(cur, prev):
    return round((cur / prev - 1) * 100, 1) if prev else None


def _period(frame: pd.DataFrame, start, end, first_seen: pd.Series) -> dict:
    part = frame.loc[(frame['date'] > start) & (frame['date'] <= end)]
    orders = part['order_id'].nunique()
    gmv = float(part['amount'].sum())
    customers = part['customer_id'].unique()
    new = int((first_seen.reindex(customers) > start).sum()) if len(customers) else 0
    return {'gmv': round(gmv, 2), 'orders': int(orders), 'aov': round(gmv / orders, 2) if orders else 0.0,
            'units': int(part['quantity'].sum()), 'active_customers': int(len(customers)), 'new_customers': new}


def revenue_kpi(df: pd.DataFrame) -> float:          # plan step 5 helpers, on real columns
    return float(df['amount'].sum())


def avg_sales(df: pd.DataFrame) -> float:
    return float(df.groupby('order_id')['amount'].sum().mean()) if len(df) else 0.0


def top_vendor(df: pd.DataFrame):
    return df.groupby('vendor_id')['amount'].sum().idxmax() if len(df) else None


def forecast_value(db: Session, inventory: pd.DataFrame, weeks: int = 4) -> list[dict]:
    """Next ``weeks`` of forecast demand turned into money (units x current price)."""
    table = intel.forecast_table(db)
    if not table or inventory.empty:
        return []
    price = inventory.set_index('product_id')['price'].astype(float)
    rows = [{'week': r['week'], 'units': r['forecast'], 'value': r['forecast'] * float(price.get(int(pid), 0))}
            for pid, weekly in table.items() if int(pid) in price.index for r in weekly[:weeks]]
    if not rows:
        return []
    out = pd.DataFrame(rows).groupby('week')[['units', 'value']].sum().round(2).reset_index()
    return out.to_dict('records')


def stockout_risk(db: Session, vendor_id: int | None, inventory: pd.DataFrame) -> dict:
    """Sales likely lost before a new delivery can arrive, for critical products."""
    alerts = pd.DataFrame(intel.alerts(db, vendor_id))
    if alerts.empty:
        return {'products': 0, 'revenue_at_risk': 0.0}
    alerts = alerts.loc[alerts['severity'] == 'critical'].merge(inventory[['product_id', 'price']], on='product_id')
    cover = alerts['days_of_cover'].fillna(0).astype(float)
    gap_days = (alerts['lead_time_days'].astype(float) - cover).clip(lower=0)
    lost = alerts['daily_demand'].fillna(0).astype(float) * gap_days * alerts['price'].astype(float)
    return {'products': int(len(alerts)), 'revenue_at_risk': round(float(lost.sum()), 2),
            'top': alerts.assign(lost=lost.round(2)).sort_values('lost', ascending=False)
            .head(5)[['product_id', 'name', 'current_stock', 'lead_time_days', 'lost']].to_dict('records')}


def compute_executive(db: Session, vendor_id: int | None) -> dict:
    from app.services import bi
    sales = intel.load_sales(db, vendor_id)
    inventory = intel.load_inventory(db, vendor_id)
    if sales.empty:
        return {'available': False, 'reason': 'No orders yet.'}
    frame = sales.assign(date=pd.to_datetime(sales['date']).dt.tz_localize(None).dt.normalize())
    end = intel._now().normalize()
    first_seen = frame.groupby('customer_id')['date'].min()
    cur = _period(frame, end - pd.to_timedelta(DAYS, unit='D'), end, first_seen)
    prev = _period(frame, end - pd.to_timedelta(2 * DAYS, unit='D'), end - pd.to_timedelta(DAYS, unit='D'), first_seen)
    kpis = {k: {'value': cur[k], 'previous': prev[k], 'change_pct': _pct(cur[k], prev[k])} for k in cur}

    last90 = frame.loc[frame['date'] > end - pd.to_timedelta(90, unit='D')]
    cats = ra_category(last90, frame, end)
    vendors = (last90.groupby('vendor_id')['amount'].sum().sort_values(ascending=False).round(2))
    names = intel.load_inventory(db)[['vendor_id', 'vendor']].drop_duplicates().set_index('vendor_id')['vendor']
    vendor_rows = [{'vendor_id': int(v), 'vendor': names.get(v, f'#{v}'), 'gmv_90d': float(g),
                    'share_pct': round(float(g / vendors.sum() * 100), 1)} for v, g in vendors.items()]
    products = last90.groupby('product_id')['amount'].sum().sort_values(ascending=False)
    pname = inventory.set_index('product_id')['name'] if not inventory.empty else pd.Series(dtype=str)
    top_product = {'product_id': int(products.index[0]), 'name': pname.get(products.index[0], ''),
                   'gmv_90d': round(float(products.iloc[0]), 2)} if len(products) else None

    monthly = bi.serve(db, 'revenue_overview', vendor_id)['data']['monthly'][-12:]
    ci = bi.serve(db, 'customer_intelligence', vendor_id)['data']
    churn = ({'high_risk_customers': ci['risk_counts'].get('High', 0), 'spend_at_risk': ci['value_at_risk_12m'],
              'expected_value_12m': ci['expected_value_12m_total']} if ci.get('available') else None)
    forecast = forecast_value(db, inventory)
    stock = stockout_risk(db, vendor_id, inventory)
    result = {
        'available': True, 'scope': 'marketplace' if vendor_id is None else f'vendor {vendor_id}',
        'period_days': DAYS, 'as_of': end.date().isoformat(), 'kpis': kpis,
        'all_time': {'gmv': round(revenue_kpi(frame), 2), 'average_order_value': round(avg_sales(frame), 2),
                     'transactions': int(len(frame)), 'orders': int(frame['order_id'].nunique()),
                     'customers': int(frame['customer_id'].nunique())},
        'top_vendor': vendor_rows[0] if vendor_rows and vendor_id is None else None,
        'top_category': cats[0] if cats else None, 'top_product': top_product,
        'vendors': vendor_rows if vendor_id is None else [], 'categories': cats,
        'monthly': monthly, 'forecast_4w': forecast,
        'forecast_4w_value': round(sum(f['value'] for f in forecast), 2),
        'risks': {'stockouts': stock, 'churn': churn,
                  'vendor_concentration_pct': vendor_rows[0]['share_pct'] if vendor_rows and vendor_id is None else None},
    }
    result['highlights'] = highlights(result)
    return result


def ra_category(last90: pd.DataFrame, frame: pd.DataFrame, end) -> list[dict]:
    prev = frame.loc[(frame['date'] <= end - pd.to_timedelta(90, unit='D')) &
                     (frame['date'] > end - pd.to_timedelta(180, unit='D'))]
    a, b = last90.groupby('category')['amount'].sum(), prev.groupby('category')['amount'].sum()
    out = pd.DataFrame({'gmv_90d': a, 'previous': b}).fillna(0).sort_values('gmv_90d', ascending=False)
    out['growth_pct'] = np.where(out['previous'] > 0, (out['gmv_90d'] / out['previous'] - 1) * 100, np.nan)
    return [{'category': c, 'gmv_90d': round(float(r.gmv_90d), 2),
             'growth_pct': None if pd.isna(r.growth_pct) else round(float(r.growth_pct), 1)}
            for c, r in out.iterrows()]


def highlights(r: dict) -> list[str]:
    """Plain-language sentences for the executive summary, generated from the numbers."""
    k, out = r['kpis'], []

    def change(v):
        return 'flat' if v is None or abs(v) < 0.5 else f'up {v:.1f}%' if v > 0 else f'down {abs(v):.1f}%'
    out.append(f"Revenue in the last {r['period_days']} days was ${k['gmv']['value']:,.0f}, "
               f"{change(k['gmv']['change_pct'])} on the previous {r['period_days']} days.")
    out.append(f"{k['orders']['value']:,} orders at an average of ${k['aov']['value']:,.2f} "
               f"(order value {change(k['aov']['change_pct'])}).")
    if r['top_category']:
        c = r['top_category']
        grow = f", {change(c['growth_pct'])} on the quarter before" if c['growth_pct'] is not None else ''
        out.append(f"{c['category']} is the biggest category over 90 days (${c['gmv_90d']:,.0f}{grow}).")
    if r['top_vendor']:
        v = r['top_vendor']
        out.append(f"{v['vendor']} leads vendors with {v['share_pct']}% of 90-day sales.")
    s = r['risks']['stockouts']
    if s['products']:
        out.append(f"{s['products']} products will run out before restock, putting about "
                   f"${s['revenue_at_risk']:,.0f} of sales at risk.")
    if r['risks']['churn']:
        out.append(f"{r['risks']['churn']['high_risk_customers']:,} customers are at high risk of not ordering "
                   'in the next 90 days.')
    if r['forecast_4w_value']:
        out.append(f"Forecast demand for the next 4 weeks is worth about ${r['forecast_4w_value']:,.0f} at current prices.")
    return out


def compute_model_health(db: Session, vendor_id: int | None = None) -> dict:
    from app.monitoring.model_monitor import model_health
    return model_health(intel.load_sales(db))
