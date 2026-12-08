"""PDF (ReportLab) and Excel (openpyxl) report generation."""

from __future__ import annotations

import os
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORT_DIR = os.path.join(ROOT_DIR, "exports")

PURPLE = colors.HexColor("#6D28D9")
PURPLE_LIGHT = colors.HexColor("#F3EEFF")
GREY = colors.HexColor("#6B7280")
XL_PURPLE = "6D28D9"
XL_PURPLE_LIGHT = "F3EEFF"


def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:60] or "project"


def _money(v, currency):
    return f"{currency} {v:,.0f}"


# ====================================================================== PDF
def generate_pdf(project: dict, currency: str, similar: list | None = None) -> str:
    os.makedirs(EXPORT_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(EXPORT_DIR, f"{_safe_name(project['name'])}_report_{stamp}.pdf")
    r = project["result"]
    co, ml, cost, tl, res, risk = (r["cocomo"], r["ml"], r["cost"], r["timeline"],
                                   r["resources"], r["risk"])

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], textColor=PURPLE, alignment=TA_LEFT, fontSize=20)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=PURPLE, spaceBefore=10, spaceAfter=6)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9.5, leading=13)
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=GREY)
    cell = ParagraphStyle("cell", parent=body, fontSize=8.5, leading=11)

    def table(data, widths, header=True):
        data = [[Paragraph(str(c), cell) if isinstance(c, str) and len(c) > 25 else c for c in row]
                for row in data]
        t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        style = [
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if header:
            style += [("BACKGROUND", (0, 0), (-1, 0), PURPLE),
                      ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                      ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                      ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PURPLE_LIGHT])]
        else:
            style += [("BACKGROUND", (0, 0), (0, -1), PURPLE_LIGHT),
                      ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold")]
        t.setStyle(TableStyle(style))
        return t

    story = [
        Paragraph("AI Project Estimation Report", h1),
        Paragraph(f"<b>{project['name']}</b> &nbsp;|&nbsp; Generated {datetime.now():%d %b %Y, %H:%M}", body),
        Spacer(1, 6),
    ]

    story += [Paragraph("Summary", h2), table([
        ["Final estimated effort", f"{r['final_effort']:.1f} person-months ({r['basis']} basis)"],
        ["Planned duration", f"{tl['planned_months']:.1f} months ({tl['start_date']} to {tl['end_date']})"],
        ["Total project cost", _money(cost["total_cost"], currency)],
        ["Recommended team size", f"{tl['recommended_team']} developers"],
        ["Risk level", f"{risk['level']} (score {risk['score']}/100)"],
    ], [55 * mm, 115 * mm], header=False)]

    story += [Paragraph("Project Inputs", h2), table([
        ["Size", f"{project['kloc']:g} KLOC", "Complexity", project["complexity"]],
        ["Project type", project["project_type"], "Team experience", project["team_experience"]],
        ["Developers", str(project["developer_count"]), "Technology", project["tech_stack"]],
        ["Hourly rate", _money(project["hourly_rate"], currency), "Hours / month", f"{project['hours_per_month']:g}"],
    ], [30 * mm, 55 * mm, 30 * mm, 55 * mm], header=False)]

    # Effort comparison chart
    d = Drawing(170 * mm, 60 * mm)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 30, 20, 150 * mm, 42 * mm
    chart.data = [[co["basic_effort"], co["effort"], ml["effort"], r["final_effort"]]]
    chart.categoryAxis.categoryNames = ["Basic COCOMO", "Intermediate COCOMO", "ML prediction", "Final"]
    chart.categoryAxis.labels.fontSize = 8
    chart.valueAxis.valueMin = 0
    chart.valueAxis.labels.fontSize = 8
    chart.bars[0].fillColor = colors.HexColor("#8B5CF6")
    chart.bars.strokeColor = None
    d.add(chart)
    d.add(String(0, 55 * mm, "Effort (person-months)", fontSize=8, fillColor=GREY))

    interval = (f"{ml['low']:.1f} - {ml['high']:.1f} PM" if ml["low"] is not None
                else "Not reported (inputs outside training data range)")
    story += [Paragraph("COCOMO vs Machine Learning", h2), table([
        ["Metric", "Value"],
        ["COCOMO mode", f"{co['mode_label']}{' (auto-detected)' if co['mode_was_auto'] else ''}"],
        ["Effort adjustment factor (EAF)", f"{co['eaf']:.3f}"],
        ["Basic COCOMO effort", f"{co['basic_effort']:.1f} PM"],
        ["Intermediate COCOMO effort", f"{co['effort']:.1f} PM"],
        ["COCOMO development time", f"{co['duration']:.1f} months"],
        ["ML predicted effort", f"{ml['effort']:.1f} PM"],
        [f"ML {ml['interval_level']}% prediction interval", interval],
        ["ML vs COCOMO difference", f"{r['difference_percent']:+.1f}%"],
    ], [80 * mm, 90 * mm]), Spacer(1, 4), d]
    if ml.get("is_synthetic"):
        story.append(Paragraph("Note: the ML model was trained on SYNTHETIC sample data. Treat its "
                               "prediction as a demonstration until it is retrained on real project data.", small))

    story += [Paragraph("Cost Estimation", h2), table([
        ["Item", "Amount"],
        ["Monthly cost per developer", _money(cost["monthly_cost_per_developer"], currency)],
        [f"Labour ({r['final_effort']:.1f} PM x monthly cost)", _money(cost["labor_cost"], currency)],
        ["Additional expenses", _money(cost["additional_expenses"], currency)],
        [f"Contingency ({cost['contingency_percent']:g}%)", _money(cost["contingency"], currency)],
        ["Total project cost", _money(cost["total_cost"], currency)],
    ], [100 * mm, 70 * mm])]

    story += [Paragraph("Timeline & Milestones", h2),
              Paragraph(f"COCOMO nominal schedule: {tl['nominal_months']:.1f} months. "
                        f"With {project['developer_count']} developers: {tl['with_team_months']:.1f} months. "
                        f"{tl['suggestion']}", body), Spacer(1, 4),
              table([["Phase", "Start", "End", "Effort (PM)", "Deliverable"]] +
                    [[m["phase"], m["start"], m["end"], f"{m['effort']:.1f}", m["deliverable"]]
                     for m in tl["milestones"]],
                    [38 * mm, 22 * mm, 22 * mm, 20 * mm, 68 * mm])]

    story += [Paragraph("Resource Planning", h2),
              table([["Role", "Count", "Allocation"]] +
                    [[x["role"], str(x["count"]), x["allocation"]] for x in res["roles"]],
                    [80 * mm, 25 * mm, 65 * mm]), Spacer(1, 4),
              Paragraph("<b>Technical resources:</b> " + "; ".join(res["technical_resources"]), body)]

    story.append(KeepTogether([Paragraph(f"Risk Assessment - {risk['level']} ({risk['score']}/100)", h2),
                               table([["Severity", "Category", "Risk", "Mitigation"]] +
                                     [[x["severity"], x["category"], x["description"], x["mitigation"]]
                                      for x in risk["items"]],
                                     [20 * mm, 24 * mm, 63 * mm, 63 * mm])]))

    if similar:
        story += [Paragraph("Historical Comparison", h2),
                  table([["Project", "Type", "KLOC", "Effort (PM)", "Months", "Cost"]] +
                        [[s["name"], s["project_type"], f"{s['kloc']:g}", f"{s['final_effort']:.1f}",
                          f"{s['planned_months']:.1f}", _money(s["total_cost"], currency)] for s in similar],
                        [45 * mm, 35 * mm, 15 * mm, 22 * mm, 18 * mm, 35 * mm])]

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"{project['name']} - Estimation Report")
    doc.build(story)
    return path


# ==================================================================== Excel
_HEADER_FILL = PatternFill("solid", fgColor=XL_PURPLE)
_LABEL_FILL = PatternFill("solid", fgColor=XL_PURPLE_LIGHT)
_THIN = Side(style="thin", color="E5E7EB")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _write_table(ws, start_row, headers, rows, money_cols=()):
    for j, h in enumerate(headers, 1):
        c = ws.cell(row=start_row, column=j, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = _HEADER_FILL
        c.border = _BORDER
        c.alignment = Alignment(vertical="center")
    for i, row in enumerate(rows, start_row + 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.border = _BORDER
            if j in money_cols:
                c.number_format = "#,##0"
            elif isinstance(v, float):
                c.number_format = "0.00"
    return start_row + len(rows) + 2


def _autosize(ws):
    for col in ws.columns:
        width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 10), 60)


def generate_excel(project: dict, currency: str, similar: list | None = None) -> str:
    os.makedirs(EXPORT_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(EXPORT_DIR, f"{_safe_name(project['name'])}_report_{stamp}.xlsx")
    r = project["result"]
    co, ml, cost, tl, res, risk = (r["cocomo"], r["ml"], r["cost"], r["timeline"],
                                   r["resources"], r["risk"])

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"AI Project Estimation Report - {project['name']}"
    ws["A1"].font = Font(bold=True, size=14, color=XL_PURPLE)
    ws["A2"] = f"Generated {datetime.now():%d %b %Y %H:%M}. Currency: {currency}"
    rows = [
        ("Project size (KLOC)", project["kloc"]), ("Complexity", project["complexity"]),
        ("Project type", project["project_type"]), ("Team experience", project["team_experience"]),
        ("Developer count", project["developer_count"]), ("Technology stack", project["tech_stack"]),
        ("Hourly rate", project["hourly_rate"]), ("Estimation basis", r["basis"]),
        ("Final effort (PM)", r["final_effort"]), ("Planned duration (months)", tl["planned_months"]),
        ("Start date", tl["start_date"]), ("End date", tl["end_date"]),
        ("Recommended team", tl["recommended_team"]), ("Total cost", cost["total_cost"]),
        ("Risk level", risk["level"]), ("Risk score", risk["score"]),
    ]
    for i, (k, v) in enumerate(rows, 4):
        a, b = ws.cell(row=i, column=1, value=k), ws.cell(row=i, column=2, value=v)
        a.font, a.fill, a.border, b.border = Font(bold=True), _LABEL_FILL, _BORDER, _BORDER
        if k in ("Total cost", "Hourly rate"):
            b.number_format = "#,##0"
    _autosize(ws)

    ws2 = wb.create_sheet("COCOMO vs ML")
    end = _write_table(ws2, 1, ["Method", "Effort (PM)"], [
        ("Basic COCOMO", co["basic_effort"]), ("Intermediate COCOMO", co["effort"]),
        ("ML prediction", ml["effort"]), ("Final estimate", r["final_effort"])])
    _write_table(ws2, end, ["Parameter", "Value"], [
        ("COCOMO mode", co["mode_label"]), ("EAF", co["eaf"]),
        ("CPLX multiplier", co["cost_drivers"]["CPLX"]), ("AEXP multiplier", co["cost_drivers"]["AEXP"]),
        ("COCOMO duration (months)", co["duration"]),
        (f"ML {ml['interval_level']}% interval low (PM)", ml["low"] if ml["low"] is not None else "n/a"),
        (f"ML {ml['interval_level']}% interval high (PM)", ml["high"] if ml["high"] is not None else "n/a"),
        ("ML training data", "SYNTHETIC sample data" if ml.get("is_synthetic") else "User-supplied data"),
    ])
    chart = BarChart()
    chart.title, chart.y_axis.title = "Effort comparison", "Person-months"
    chart.add_data(Reference(ws2, min_col=2, min_row=1, max_row=5), titles_from_data=True)
    chart.set_categories(Reference(ws2, min_col=1, min_row=2, max_row=5))
    chart.height, chart.width = 7, 14
    ws2.add_chart(chart, "D2")
    _autosize(ws2)

    ws3 = wb.create_sheet("Cost")
    _write_table(ws3, 1, ["Item", f"Amount ({currency})"], [
        ("Monthly cost per developer", cost["monthly_cost_per_developer"]),
        ("Labour cost", cost["labor_cost"]), ("Additional expenses", cost["additional_expenses"]),
        (f"Contingency ({cost['contingency_percent']:g}%)", cost["contingency"]),
        ("Total cost", cost["total_cost"])], money_cols=(2,))
    _autosize(ws3)

    ws4 = wb.create_sheet("Timeline")
    _write_table(ws4, 1, ["Phase", "Start", "End", "Months", "Effort (PM)", "Deliverable"],
                 [(m["phase"], m["start"], m["end"], m["months"], m["effort"], m["deliverable"])
                  for m in tl["milestones"]])
    _autosize(ws4)

    ws5 = wb.create_sheet("Resources")
    end = _write_table(ws5, 1, ["Role", "Count", "Allocation"],
                       [(x["role"], x["count"], x["allocation"]) for x in res["roles"]])
    _write_table(ws5, end, ["Technical resources"], [(t,) for t in res["technical_resources"]])
    _autosize(ws5)

    ws6 = wb.create_sheet("Risks")
    _write_table(ws6, 1, ["Severity", "Category", "Risk", "Mitigation"],
                 [(x["severity"], x["category"], x["description"], x["mitigation"]) for x in risk["items"]])
    _autosize(ws6)

    if similar:
        ws7 = wb.create_sheet("Historical Comparison")
        _write_table(ws7, 1, ["Project", "Type", "KLOC", "Effort (PM)", "Months", f"Cost ({currency})"],
                     [(s["name"], s["project_type"], s["kloc"], s["final_effort"], s["planned_months"],
                       s["total_cost"]) for s in similar], money_cols=(6,))
        _autosize(ws7)

    wb.save(path)
    return path


def generate_history_excel(projects: list, currency: str) -> str:
    os.makedirs(EXPORT_DIR, exist_ok=True)
    path = os.path.join(EXPORT_DIR, f"project_history_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "Project History"
    _write_table(ws, 1, ["ID", "Project", "Type", "KLOC", "Complexity", "Experience", "Developers",
                         "Technology", "COCOMO (PM)", "ML (PM)", "Final (PM)", "Months",
                         f"Total cost ({currency})", "Risk", "Start", "End", "Last updated"],
                 [(p["id"], p["name"], p["project_type"], p["kloc"], p["complexity"],
                   p["team_experience"], p["developer_count"], p["tech_stack"], p["cocomo_effort"],
                   p["ml_effort"], p["final_effort"], p["planned_months"], p["total_cost"],
                   p["risk_level"], p["start_date"], p["end_date"], p["updated_at"]) for p in projects],
                 money_cols=(13,))
    _autosize(ws)
    wb.save(path)
    return path
