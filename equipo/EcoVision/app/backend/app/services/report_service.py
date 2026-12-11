from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlmodel import Session, select

from app.core.rules_loader import get_category_map
from app.db.models import WasteEvent, utc_now
from app.schemas.analytics import DataScope
from app.schemas.rules import WasteRulesConfig
from app.services.analytics_service import (
    get_contamination_metrics,
    get_insights,
    get_summary,
)
from app.services.bin_service import ensure_utc, get_bins_status

logger = logging.getLogger(__name__)

_FONTS_REGISTERED = False
_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _ensure_unicode_fonts() -> tuple[str, str]:
    """Register local Windows TrueType fonts once for full Spanish UTF-8 support."""
    global _FONTS_REGISTERED, _FONT_REGULAR, _FONT_BOLD
    if _FONTS_REGISTERED:
        return _FONT_REGULAR, _FONT_BOLD

    candidates = [
        ("EcoSans", Path(r"C:\Windows\Fonts\segoeui.ttf"), "EcoSans-Bold", Path(r"C:\Windows\Fonts\segoeuib.ttf")),
        ("EcoArial", Path(r"C:\Windows\Fonts\arial.ttf"), "EcoArial-Bold", Path(r"C:\Windows\Fonts\arialbd.ttf")),
    ]
    for reg_name, reg_path, bold_name, bold_path in candidates:
        if reg_path.exists() and bold_path.exists():
            try:
                pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                _FONT_REGULAR = reg_name
                _FONT_BOLD = bold_name
                break
            except Exception as exc:  # pragma: no cover - defensive fallback
                logger.warning("Could not register TTF font %s: %s", reg_path, exc)

    _FONTS_REGISTERED = True
    return _FONT_REGULAR, _FONT_BOLD


def _scope_badge_text(data_scope: DataScope, has_demo_data: bool) -> str:
    if data_scope == "real_only":
        return "SOLO DATOS REALES MEDIDOS EN VIVO"
    if data_scope == "demo_only":
        return "SOLO DATOS SIMULADOS (MODO DEMO)"
    if has_demo_data:
        return "INCLUYE DATOS SIMULADOS DEL MODO DEMO"
    return "DATOS REALES EN VIVO (SIN REGISTROS DEMO)"


def generate_esg_csv(
    session: Session,
    rules: WasteRulesConfig,
    *,
    data_scope: DataScope = "all",
    hours: int = 168,
) -> bytes:
    """Generate UTF-8 with BOM CSV tabular ESG export compatible with Excel."""
    now = utc_now()
    cutoff = now - timedelta(hours=max(1, hours))
    cat_map = get_category_map(rules)

    stmt = select(WasteEvent)
    if data_scope == "real_only":
        stmt = stmt.where(WasteEvent.is_demo == False)  # noqa: E712
    elif data_scope == "demo_only":
        stmt = stmt.where(WasteEvent.is_demo == True)  # noqa: E712

    rows = [
        ev
        for ev in session.exec(
            stmt.order_by(WasteEvent.created_at.desc(), WasteEvent.id.desc())  # type: ignore[union-attr]
        ).all()
        if ensure_utc(ev.created_at) >= cutoff
    ]

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "created_at",
            "session_batch_id",
            "category_id",
            "category_name",
            "is_recyclable",
            "confidence",
            "estimated_weight_g",
            "co2_saved_g",
            "eco_points_awarded",
            "team_code",
            "is_contamination_prevented",
            "contamination_reason",
            "is_corrected",
            "detection_source",
            "is_demo",
        ]
    )

    for ev in rows:
        rule = cat_map.get(ev.category_id)  # type: ignore[arg-type]
        cat_name = rule.display_name if rule is not None else ev.category_id
        writer.writerow(
            [
                ev.id,
                ensure_utc(ev.created_at).isoformat().replace("+00:00", "Z"),
                ev.session_batch_id,
                ev.category_id,
                cat_name,
                ev.is_recyclable,
                f"{ev.confidence:.4f}",
                f"{ev.estimated_weight_g:.2f}",
                f"{ev.co2_saved_g:.2f}",
                ev.eco_points_awarded,
                ev.team_code or "",
                ev.is_contamination_prevented,
                ev.contamination_reason or "",
                ev.is_corrected,
                ev.detection_source,
                ev.is_demo,
            ]
        )

    return ("\ufeff" + output.getvalue()).encode("utf-8")


def generate_esg_pdf(
    session: Session,
    rules: WasteRulesConfig,
    *,
    data_scope: DataScope = "all",
    hours: int = 168,
    active_prototypes_count: int = 0,
    empirical_benchmark_precision_pct: float = 84.85,
) -> bytes:
    """Generate a 100% offline executive ESG PDF report using ReportLab (ADR-005)."""
    font_regular, font_bold = _ensure_unicode_fonts()
    now: datetime = utc_now()

    summary = get_summary(
        session, rules, data_scope=data_scope, hours=hours, now=now
    )
    bins = get_bins_status(session, rules, data_scope=data_scope, now=now)
    contamination = get_contamination_metrics(
        session, data_scope=data_scope, hours=hours
    )
    insights = get_insights(
        session,
        rules,
        data_scope=data_scope,
        hours=hours,
        active_prototypes_count=active_prototypes_count,
        empirical_benchmark_precision_pct=empirical_benchmark_precision_pct,
        now=now,
    )
    cat_map = get_category_map(rules)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.6 * cm,
        title="EcoVision (SortData) — Reporte Ejecutivo ESG",
        author="EcoVision Edge AI",
    )

    base_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EcoTitle",
        parent=base_styles["Heading1"],
        fontName=font_bold,
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "EcoSubtitle",
        parent=base_styles["Normal"],
        fontName=font_regular,
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "EcoSection",
        parent=base_styles["Heading2"],
        fontName=font_bold,
        fontSize=12,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "EcoBody",
        parent=base_styles["Normal"],
        fontName=font_regular,
        fontSize=9,
        textColor=colors.HexColor("#334155"),
        leading=13,
    )
    badge_bg = (
        colors.HexColor("#FEF3C7")
        if (data_scope == "demo_only" or (data_scope == "all" and summary.has_demo_data))
        else colors.HexColor("#DCFCE7")
    )
    badge_fg = (
        colors.HexColor("#92400E")
        if (data_scope == "demo_only" or (data_scope == "all" and summary.has_demo_data))
        else colors.HexColor("#166534")
    )
    badge_style = ParagraphStyle(
        "EcoBadge",
        parent=base_styles["Normal"],
        fontName=font_bold,
        fontSize=8.5,
        textColor=badge_fg,
    )

    elements: list[object] = []

    # Header
    elements.append(
        Paragraph(
            f"{rules.station_defaults.station_name} — Reporte Ejecutivo ESG",
            title_style,
        )
    )
    elements.append(
        Paragraph(
            f"Generado (UTC): {now.strftime('%Y-%m-%d %H:%M:%S')} | Ventana analizada: últimas {hours} horas | Reglas v{rules.schema_version}",
            subtitle_style,
        )
    )

    badge_table = Table(
        [[Paragraph(f"ALCANCE DE DATOS: {_scope_badge_text(data_scope, summary.has_demo_data)}", badge_style)]],
        colWidths=[17.8 * cm],
    )
    badge_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), badge_bg),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(badge_table)
    elements.append(Spacer(1, 0.35 * cm))

    # Executive KPI cards
    kpi_data = [
        [
            "Total Clasificados",
            "Tasa de Reciclaje",
            "Material Est. (kg)",
            "CO2 Evitado Est. (kg)",
            "Contam. Evitada",
        ],
        [
            f"{summary.total_items}",
            f"{summary.recycling_rate_pct:.1f}%",
            f"{summary.estimated_weight_kg:.2f} kg",
            f"{summary.estimated_co2_saved_kg:.2f} kg",
            f"{summary.contamination_prevented_count}",
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[3.56 * cm] * 5)
    kpi_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#475569")),
                ("FONTNAME", (0, 1), (-1, 1), font_bold),
                ("FONTSIZE", (0, 1), (-1, 1), 13),
                ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#0F172A")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(kpi_table)
    elements.append(Spacer(1, 0.22 * cm))

    # Environmental equivalences & circular value banner
    eq = insights.equivalences
    eq_data = [
        [
            "Auto Evitado (EPA)",
            "Cargas de Smartphone",
            "Agua Ahorrada Est.",
            "Valor Circular Est.",
        ],
        [
            f"{eq.car_km_avoided:.2f} km",
            f"{eq.phone_charges_equivalent:,}",
            f"{eq.water_liters_saved:.1f} L",
            f"${eq.estimated_circular_value_mxn:.2f} MXN",
        ],
    ]
    eq_table = Table(eq_data, colWidths=[4.45 * cm] * 4)
    eq_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTSIZE", (0, 0), (-1, 0), 7.8),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#065F46")),
                ("FONTNAME", (0, 1), (-1, 1), font_bold),
                ("FONTSIZE", (0, 1), (-1, 1), 11.5),
                ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#064E3B")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ECFDF5")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#A7F3D0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1FAE5")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(eq_table)

    # Breakdown by material table
    elements.append(Paragraph("1. Distribución por Categoría de Residuo", section_style))
    cat_rows = [
        [
            "Categoría",
            "Contenedor / Forma",
            "Ítems",
            "% Total",
            "Peso Est. (g)",
            "CO2 Evitado Est. (g)",
        ]
    ]
    chart_values: list[int] = []
    chart_labels: list[str] = []
    for item in summary.by_category:
        rule = cat_map[item.category_id]
        chart_values.append(item.count)
        chart_labels.append(rule.short_label)
        cat_rows.append(
            [
                rule.display_name,
                f"{rule.accessibility.shape_label_es}",
                str(item.count),
                f"{item.percentage:.1f}%",
                f"{item.estimated_weight_g:.1f}",
                f"{item.co2_saved_g:.1f}",
            ]
        )

    cat_table = Table(
        cat_rows,
        colWidths=[4.2 * cm, 3.0 * cm, 2.0 * cm, 2.2 * cm, 3.0 * cm, 3.4 * cm],
    )
    cat_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTNAME", (0, 1), (-1, -1), font_regular),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(cat_table)
    elements.append(Spacer(1, 0.3 * cm))

    # Native ReportLab vector bar chart
    drawing = Drawing(17.8 * cm, 5.0 * cm)
    chart = VerticalBarChart()
    chart.x = 1.4 * cm
    chart.y = 0.8 * cm
    chart.height = 3.6 * cm
    chart.width = 15.2 * cm
    chart.data = [chart_values]
    chart.categoryAxis.categoryNames = chart_labels
    chart.categoryAxis.labels.fontName = font_regular
    chart.categoryAxis.labels.fontSize = 8
    chart.valueAxis.valueMin = 0
    max_val = max(chart_values) if chart_values else 0
    chart.valueAxis.valueMax = max(5, int(max_val * 1.2) + 1)
    chart.valueAxis.labels.fontName = font_regular
    chart.valueAxis.labels.fontSize = 8
    chart.bars[0].fillColor = colors.HexColor("#1D4ED8")
    for idx, item in enumerate(summary.by_category):
        rule = cat_map[item.category_id]
        chart.bars[(0, idx)].fillColor = colors.HexColor(rule.accessibility.color_hex)
    drawing.add(chart)
    elements.append(drawing)

    # Bin operational status & ETA
    elements.append(Paragraph("2. Estado Operativo de Contenedores y ETA de Vaciado", section_style))
    bin_rows = [["Contenedor", "Ítems", "Llenado %", "Ritmo/h", "ETA Vaciado", "Estado"]]
    for b in bins:
        rule = cat_map[b.category_id]
        status_txt = "ALERTA >=80%" if b.alert_active else "Normal"
        bin_rows.append(
            [
                rule.display_name,
                f"{b.current_items_count}/{b.max_capacity_items}",
                f"{b.fill_percentage:.1f}%",
                f"{b.items_per_hour_rate:.1f}",
                b.eta_label,
                status_txt,
            ]
        )

    bin_table = Table(
        bin_rows,
        colWidths=[4.2 * cm, 2.3 * cm, 2.3 * cm, 2.2 * cm, 3.8 * cm, 3.0 * cm],
    )
    bin_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTNAME", (0, 1), (-1, -1), font_regular),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (1, 0), (3, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(bin_table)

    # Contamination prevented index
    elements.append(Paragraph("3. Índice de Contaminación Evitada", section_style))
    elements.append(
        Paragraph(
            f"Total de residuos contaminantes o dudosos interceptados: <b>{contamination.total_prevented}</b> "
            f"(No reciclables interceptados: {contamination.by_reason['non_recyclable_intercepted']}, "
            f"Baja confianza redirigida: {contamination.by_reason['low_confidence_redirected']}, "
            f"Corrección manual preventiva: {contamination.by_reason['manual_correction_prevented']}). "
            f"Lotes reciclables protegidos estimados: <b>{contamination.estimated_protected_batches}</b>.",
            body_style,
        )
    )

    # Prescriptive recommendations & AI Data Quality
    dq = insights.data_quality
    elements.append(
        Paragraph("4. Recomendaciones Prescriptivas y Calidad del Dato IA", section_style)
    )
    dq_table = Table(
        [
            [
                "Confianza Media IA",
                "Alta Confianza (>=60%)",
                "Muestras HITL Verif.",
                "Prototipos Vivos",
                "Rondas Ahorradas/Día",
            ],
            [
                f"{dq.avg_confidence_pct:.1f}%",
                f"{dq.high_confidence_rate_pct:.1f}%",
                str(dq.verified_active_learning_count),
                str(dq.active_prototypes_count),
                f"{eq.estimated_rounds_saved_per_day}/día",
            ],
        ],
        colWidths=[3.56 * cm] * 5,
    )
    dq_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), font_bold),
                ("FONTSIZE", (0, 0), (-1, 0), 7.8),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("FONTNAME", (0, 1), (-1, 1), font_bold),
                ("FONTSIZE", (0, 1), (-1, 1), 11),
                ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#0F172A")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EFF6FF")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#BFDBFE")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DBEAFE")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(dq_table)
    elements.append(Spacer(1, 0.2 * cm))

    severity_labels = {
        "critical": "CRITICA",
        "opportunity": "OPTIMIZACION",
        "quality": "CALIDAD IA",
    }
    for rec in insights.recommendations:
        sev_label = severity_labels.get(rec.severity, "INFO")
        elements.append(
            Paragraph(
                f"<b>[{sev_label}] {escape(rec.title)}:</b> {escape(rec.detail)} "
                f"<i>Indicador:</i> {escape(rec.metric_highlight)}.",
                body_style,
            )
        )
        elements.append(Spacer(1, 0.1 * cm))

    # Mandatory methodology disclaimer (Rule 16)
    elements.append(Spacer(1, 0.25 * cm))
    elements.append(
        Paragraph(
            f"<b>Nota metodológica (Transparencia ESG):</b> {escape(rules.methodology_notes.disclaimer_es)} "
            f"Referencia: {escape(rules.methodology_notes.co2_basis)}",
            body_style,
        )
    )

    def _draw_footer(canvas_obj: object, doc_obj: object) -> None:
        canvas_obj.saveState()  # type: ignore[attr-defined]
        canvas_obj.setStrokeColor(colors.HexColor("#CBD5E1"))  # type: ignore[attr-defined]
        canvas_obj.setLineWidth(0.5)  # type: ignore[attr-defined]
        canvas_obj.line(1.6 * cm, 1.15 * cm, A4[0] - 1.6 * cm, 1.15 * cm)  # type: ignore[attr-defined]
        canvas_obj.setFont(font_regular, 7.5)  # type: ignore[attr-defined]
        canvas_obj.setFillColor(colors.HexColor("#64748B"))  # type: ignore[attr-defined]
        canvas_obj.drawString(  # type: ignore[attr-defined]
            1.6 * cm,
            0.78 * cm,
            "EcoVision (SortData) · Reporte Ejecutivo ESG generado 100% Offline por Edge AI",
        )
        canvas_obj.drawRightString(  # type: ignore[attr-defined]
            A4[0] - 1.6 * cm,
            0.78 * cm,
            f"Página {doc_obj.page}",  # type: ignore[attr-defined]
        )
        canvas_obj.restoreState()  # type: ignore[attr-defined]

    doc.build(elements, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return buffer.getvalue()
