"""One-page executive PDF: KPIs vs the previous period, highlights, revenue and forecast, vendors, risks."""
from __future__ import annotations

from io import BytesIO

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import settings
from app.reports.pdf_reports import AMBER, GRID, INK, MUTED, RED, TEAL, _money, _table

GREEN = colors.HexColor('#2F7D4A')


def _kpi_cells(kpis: dict):
    label = ParagraphStyle('l', fontName='Helvetica', fontSize=8, textColor=MUTED)
    value = ParagraphStyle('v', fontName='Helvetica-Bold', fontSize=15, textColor=INK, leading=18)
    items = [('Revenue, 30 days', _money(kpis['gmv']['value']), kpis['gmv']['change_pct']),
             ('Orders', f"{kpis['orders']['value']:,}", kpis['orders']['change_pct']),
             ('Avg order value', _money(kpis['aov']['value']), kpis['aov']['change_pct']),
             ('Active customers', f"{kpis['active_customers']['value']:,}", kpis['active_customers']['change_pct'])]
    rows = [[Paragraph(i[0], label) for i in items], [Paragraph(i[1], value) for i in items], []]
    for _, _, ch in items:
        color = MUTED if ch is None else GREEN if ch >= 0 else RED
        text = 'no previous data' if ch is None else f'{ch:+.1f}% vs previous 30 days'
        rows[2].append(Paragraph(text, ParagraphStyle('d', fontName='Helvetica', fontSize=7.5, textColor=color)))
    t = Table(rows, colWidths=[44 * mm] * 4)
    t.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 2), (-1, 2), 6),
                           ('LINEBELOW', (0, 2), (-1, 2), 0.3, GRID)]))
    return t


def _chart(monthly: list[dict], forecast: list[dict]):
    d = Drawing(176 * mm, 58 * mm)
    months = monthly[-9:]
    if not months:
        return d
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 14 * mm, 9 * mm, 158 * mm, 42 * mm
    values = [m['gmv'] for m in months] + [sum(f['value'] for f in forecast)] if forecast else [m['gmv'] for m in months]
    chart.data = [values]
    names = [m['period'][2:] + ('*' if m.get('partial') else '') for m in months]
    chart.categoryAxis.categoryNames = names + (['next 4w'] if forecast else [])
    for axis in (chart.categoryAxis.labels, chart.valueAxis.labels):
        axis.fontSize, axis.fillColor = 7, MUTED
    chart.valueAxis.valueMin = 0
    chart.valueAxis.labelTextFormat = lambda v: f'{v / 1000:,.0f}k' if v >= 1000 else f'{v:,.0f}'
    chart.valueAxis.visibleGrid, chart.valueAxis.gridStrokeColor = True, GRID
    chart.bars[0].fillColor, chart.bars[0].strokeColor = TEAL, None
    for i, m in enumerate(months):
        if m.get('partial'):
            chart.bars[(0, i)].fillColor = colors.HexColor('#9FCFCE')
    if forecast:
        chart.bars[(0, len(months))].fillColor = colors.HexColor('#5B4BC4')
    d.add(chart)
    d.add(String(14 * mm, 54 * mm, 'Revenue by month, and forecast demand value for the next 4 weeks (violet)',
                 fontName='Helvetica-Bold', fontSize=8.5, fillColor=INK))
    return d


def build_executive_pdf(data: dict, health: dict | None, scope: str) -> bytes:
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=17 * mm, rightMargin=17 * mm, topMargin=14 * mm,
                            bottomMargin=12 * mm, title='ShopSense executive report', author='ShopSense')
    h = ParagraphStyle('h', fontName='Helvetica-Bold', fontSize=11.5, textColor=INK, spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle('b', fontName='Helvetica', fontSize=9, textColor=INK, leading=12.5, leftIndent=8,
                          bulletIndent=0)
    note = ParagraphStyle('n', fontName='Helvetica', fontSize=7.5, textColor=MUTED, leading=10)
    story = [Paragraph('ShopSense executive report', ParagraphStyle('t', fontName='Helvetica-Bold', fontSize=20,
                                                                    textColor=INK, spaceAfter=2)),
             Paragraph(f"{scope} · as of {data.get('as_of', '')} · ShopSense {settings.version}", note), Spacer(1, 8)]
    if not data.get('available'):
        story.append(Paragraph(data.get('reason', 'No data yet.'), body))
        doc.build(story)
        return out.getvalue()
    story += [_kpi_cells(data['kpis']), Spacer(1, 6), Paragraph('Highlights', h)]
    story += [Paragraph(text, body, bulletText='•') for text in data['highlights']]
    story += [Spacer(1, 4), _chart(data['monthly'], data['forecast_4w'])]
    side = []
    if data['vendors']:
        side.append(_table([['Vendor', '90-day GMV', 'Share']] +
                           [[v['vendor'], _money(v['gmv_90d']), f"{v['share_pct']}%"] for v in data['vendors'][:5]],
                           [44 * mm, 26 * mm, 14 * mm]))
    cats = data['categories'][:5]
    cat_table = _table([['Category', '90-day GMV', 'Growth']] +
                       [[c['category'], _money(c['gmv_90d']),
                         '–' if c['growth_pct'] is None else f"{c['growth_pct']:+.1f}%"] for c in cats],
                       [40 * mm, 26 * mm, 16 * mm])
    story.append(Paragraph('Vendors and categories, last 90 days', h))
    story.append(Table([[side[0] if side else '', cat_table]], colWidths=[88 * mm, 88 * mm],
                       style=[('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
    risk = data['risks']
    rows = [['Risk', 'Size']]
    if risk['stockouts']['products']:
        rows.append([f"{risk['stockouts']['products']} products run out before restock",
                     f"{_money(risk['stockouts']['revenue_at_risk'])} sales at risk"])
    if risk['churn']:
        rows.append([f"{risk['churn']['high_risk_customers']:,} customers at high churn risk",
                     f"{_money(risk['churn']['spend_at_risk'])} lifetime spend"])
    if risk['vendor_concentration_pct'] is not None:
        rows.append(['Share of sales from the largest vendor', f"{risk['vendor_concentration_pct']}%"])
    story += [Paragraph('Risks', h), _table(rows, [110 * mm, 66 * mm])]
    if health:
        rows = [['Model', 'Status', 'Measure']]
        for m in health['models']:
            measure = (f"MAE {m['mae']:.1f} units/week (baseline {m['baseline_mae']:.1f}), accuracy {m['accuracy_pct']:.1f}%"
                       if m['model'] == 'InventoryForecast' and 'mae' in m else
                       f"ROC AUC {m['roc_auc']:.2f}" if 'roc_auc' in m else
                       f"hit rate {m['hit_rate_at_10_pct']:.1f}%" if m.get('hit_rate_at_10_pct') else m.get('reason', ''))
            rows.append([m['model'], m['status'], measure])
        t = _table(rows, [40 * mm, 34 * mm, 102 * mm], align_right_from=9)
        for i, m in enumerate(health['models'], start=1):
            color = GREEN if m['status'] == 'Healthy' else AMBER if m['status'] in ('Watch', 'No data') else RED
            t.setStyle(TableStyle([('TEXTCOLOR', (1, i), (1, i), color)]))
        story += [Paragraph('Model health', h), t]
    story += [Spacer(1, 6), Paragraph('Revenue is item value on placed orders (GMV), not collected payment or profit. '
                                      '* month to date. Demo currency.', note)]
    doc.build(story)
    return out.getvalue()
