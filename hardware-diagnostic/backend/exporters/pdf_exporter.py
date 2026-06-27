"""
PDF report exporter using ReportLab.
Falls back to plain HTML if ReportLab is not installed.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


def export_pdf(snapshot_dict: dict, output_path: str | Path) -> Path:
    """Export a SystemSnapshot dict to PDF. Returns the output path."""
    try:
        return _export_with_reportlab(snapshot_dict, Path(output_path))
    except ImportError:
        return _export_as_html(snapshot_dict, Path(str(output_path).replace(".pdf", ".html")))


# ── ReportLab implementation ──────────────────────────────────────────────

def _export_with_reportlab(data: dict, out: Path) -> Path:
    from reportlab.lib import colors  # type: ignore[import]
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (  # type: ignore[import]
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
    )

    doc = SimpleDocTemplate(str(out), pagesize=A4,
                            leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    elements = []

    # Title
    title_style = ParagraphStyle("Title", parent=styles["Title"],
                                 textColor=colors.HexColor("#1a237e"),
                                 fontSize=22, spaceAfter=6)
    elements.append(Paragraph("Hardware Diagnostic Report", title_style))
    elements.append(Paragraph(
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} &nbsp;|&nbsp; "
        f"OS: {data.get('os_info', {}).get('system', 'Unknown')}",
        styles["Normal"],
    ))
    elements.append(HRFlowable(width="100%", thickness=1,
                                color=colors.HexColor("#1a237e"), spaceAfter=12))

    # Executive Summary
    elements.append(Paragraph("Executive Summary", styles["Heading2"]))
    bottleneck = data.get("bottleneck", {})
    recs = data.get("recommendations", {}).get("recommendations", [])

    summary_data = [
        ["Metric", "Value"],
        ["Primary Bottleneck", bottleneck.get("limiting_component", "N/A")],
        ["Bottleneck Score", f"{bottleneck.get('bottleneck_score', 0):.1f}/100"],
        ["Thermal Status", data.get("thermals", {}).get("status", "Unknown")],
        ["Recommendations", str(len(recs))],
    ]
    t = Table(summary_data, colWidths=[8*cm, 9*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a237e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e8eaf6")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 0.5*cm))

    # Component Details
    elements.append(Paragraph("Component Details", styles["Heading2"]))
    cpu = data.get("cpu", {})
    gpu_list = data.get("gpu", [{}])
    gpu = gpu_list[0] if gpu_list else {}
    ram = data.get("ram", {})
    storage_list = data.get("storage", [{}])

    comp_data = [
        ["Component", "Model / Info", "Status"],
        ["CPU", cpu.get("model", "N/A"), f"{cpu.get('usage_percent', 0):.0f}% usage"],
        ["GPU", gpu.get("model", "N/A"), f"{gpu.get('gpu_usage_pct', 0):.0f}% usage"],
        ["RAM", f"{ram.get('total_gb', 0)}GB {ram.get('ddr_type', '')}", f"{ram.get('usage_percent', 0):.0f}% used"],
        ["Storage", storage_list[0].get("model", "N/A") if storage_list else "N/A",
         storage_list[0].get("health_status", "Unknown") if storage_list else "Unknown"],
    ]
    t2 = Table(comp_data, colWidths=[4*cm, 9*cm, 4*cm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#283593")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e8eaf6")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t2)
    elements.append(Spacer(1, 0.5*cm))

    # Recommendations
    if recs:
        elements.append(Paragraph("Upgrade Recommendations", styles["Heading2"]))
        for i, rec in enumerate(recs, 1):
            elements.append(Paragraph(
                f"{i}. {rec.get('category', '').replace('_', ' ')} — "
                f"{rec.get('suggested_component', '')} "
                f"(+{rec.get('performance_gain_pct', 0):.0f}% / "
                f"${rec.get('estimated_cost_usd', 0):.0f})",
                styles["Heading3"],
            ))
            elements.append(Paragraph(rec.get("justification", ""), styles["Normal"]))
            elements.append(Spacer(1, 0.3*cm))

    doc.build(elements)
    return out


# ── HTML fallback ─────────────────────────────────────────────────────────

def _export_as_html(data: dict, out: Path) -> Path:
    bottleneck = data.get("bottleneck", {})
    recs = data.get("recommendations", {}).get("recommendations", [])
    cpu = data.get("cpu", {})
    gpu_list = data.get("gpu", [{}])
    gpu = gpu_list[0] if gpu_list else {}
    ram = data.get("ram", {})
    storage_list = data.get("storage", [{}])
    storage = storage_list[0] if storage_list else {}
    thermals = data.get("thermals", {})

    rec_rows = "".join(
        f"""<tr>
          <td>{r.get('category','').replace('_',' ')}</td>
          <td>{r.get('suggested_component','')}</td>
          <td>+{r.get('performance_gain_pct',0):.0f}%</td>
          <td>${r.get('estimated_cost_usd',0):.0f}</td>
        </tr>"""
        for r in recs
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Hardware Diagnostic Report</title>
<style>
  body{{font-family:Arial,sans-serif;margin:2cm;color:#212121}}
  h1{{color:#1a237e}} h2{{color:#283593;border-bottom:2px solid #283593;padding-bottom:4px}}
  table{{border-collapse:collapse;width:100%;margin-bottom:20px}}
  th{{background:#1a237e;color:white;padding:8px;text-align:left}}
  td{{padding:8px;border:1px solid #ccc}}
  tr:nth-child(even){{background:#e8eaf6}}
  .badge-ok{{color:green;font-weight:bold}}
  .badge-warn{{color:orange;font-weight:bold}}
  .badge-crit{{color:red;font-weight:bold}}
</style>
</head>
<body>
<h1>Hardware Diagnostic Report</h1>
<p><strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M')} &nbsp;|&nbsp;
   <strong>OS:</strong> {data.get('os_info',{}).get('system','Unknown')}</p>

<h2>Executive Summary</h2>
<table>
  <tr><th>Metric</th><th>Value</th></tr>
  <tr><td>Primary Bottleneck</td><td><strong>{bottleneck.get('limiting_component','N/A')}</strong></td></tr>
  <tr><td>Bottleneck Score</td><td>{bottleneck.get('bottleneck_score',0):.1f}/100</td></tr>
  <tr><td>Thermal Status</td><td class="badge-{'ok' if thermals.get('status')=='OK' else 'crit'}">{thermals.get('status','Unknown')}</td></tr>
  <tr><td>Total Recommendations</td><td>{len(recs)}</td></tr>
</table>

<h2>Component Details</h2>
<table>
  <tr><th>Component</th><th>Model</th><th>Status</th></tr>
  <tr><td>CPU</td><td>{cpu.get('model','N/A')}</td><td>{cpu.get('usage_percent',0):.0f}% usage</td></tr>
  <tr><td>GPU</td><td>{gpu.get('model','N/A')}</td><td>{gpu.get('gpu_usage_pct',0):.0f}% usage</td></tr>
  <tr><td>RAM</td><td>{ram.get('total_gb',0)}GB {ram.get('ddr_type','')}</td><td>{ram.get('usage_percent',0):.0f}% used</td></tr>
  <tr><td>Storage</td><td>{storage.get('model','N/A')}</td><td>{storage.get('health_status','Unknown')}</td></tr>
  <tr><td>CPU Temp</td><td colspan="2">{thermals.get('cpu_temp_c','N/A')}°C</td></tr>
</table>

<h2>Performance Index</h2>
<table>
  <tr><th>Component</th><th>PI (0-100)</th><th>Bottleneck Score</th></tr>
  {''.join(f"<tr><td>{k}</td><td>{v:.1f}</td><td>{bottleneck.get('all_bottleneck_scores',{{}}).get(k,0):.1f}</td></tr>"
           for k,v in bottleneck.get('performance_index',{{}}).items())}
</table>

<h2>Upgrade Recommendations</h2>
<table>
  <tr><th>Category</th><th>Suggested Component</th><th>Gain</th><th>Cost</th></tr>
  {rec_rows if rec_rows else '<tr><td colspan="4">No recommendations</td></tr>'}
</table>
</body>
</html>"""

    out.write_text(html, encoding="utf-8")
    return out
