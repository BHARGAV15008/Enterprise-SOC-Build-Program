"""enterprise.reporting.pdf_builder — PDF report builder using ReportLab.

Generates structured PDF reports with:
  - Cover page (title, date, classification, customer name)
  - Table of contents
  - Executive summary
  - KPI tables
  - Incident summary
  - Compliance evidence appendix
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, Image, ListFlowable, ListItem,
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY


class PDFBuilder:
    """Builds a PDF report from structured data.

    Usage:
        builder = PDFBuilder()
        builder.add_cover_page(title="SOC 2 Q4 2026 Report", customer="HSb")
        builder.add_section("Executive Summary", "This quarter saw...")
        builder.add_kpi_table([{"kpi": "MTTD", "target": "< 15 min", "actual": "8 min"}])
        pdf_bytes = builder.build()
        with open("report.pdf", "wb") as f:
            f.write(pdf_bytes)
    """

    def __init__(self):
        self._styles = getSampleStyleSheet()
        self._story: list[Any] = []
        self._add_custom_styles()

    def _add_custom_styles(self) -> None:
        self._styles.add(ParagraphStyle(
            name="CoverTitle",
            parent=self._styles["Title"],
            fontSize=28,
            leading=34,
            spaceAfter=20,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0A1628"),
        ))
        self._styles.add(ParagraphStyle(
            name="CoverSubtitle",
            parent=self._styles["Normal"],
            fontSize=14,
            leading=18,
            spaceAfter=12,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#3B82F6"),
        ))
        self._styles.add(ParagraphStyle(
            name="CoverMeta",
            parent=self._styles["Normal"],
            fontSize=11,
            leading=15,
            spaceAfter=6,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#6B7280"),
        ))
        self._styles.add(ParagraphStyle(
            name="SectionHeading",
            parent=self._styles["Heading1"],
            fontSize=18,
            leading=22,
            spaceBefore=20,
            spaceAfter=12,
            textColor=colors.HexColor("#0A1628"),
        ))
        self._styles.add(ParagraphStyle(
            name="SubHeading",
            parent=self._styles["Heading2"],
            fontSize=14,
            leading=18,
            spaceBefore=14,
            spaceAfter=8,
            textColor=colors.HexColor("#3B82F6"),
        ))
        self._styles.add(ParagraphStyle(
            name="ReportBody",
            parent=self._styles["Normal"],
            fontSize=10,
            leading=14,
            spaceAfter=8,
            alignment=TA_JUSTIFY,
            textColor=colors.HexColor("#111827"),
        ))

    def add_cover_page(
        self,
        title: str,
        customer: str = "",
        framework: str = "",
        period: str = "",
        classification: str = "CONFIDENTIAL · For Authorized Review",
    ) -> None:
        """Add a cover page with title, customer, and classification."""
        self._story.append(Spacer(1, 6 * cm))
        self._story.append(Paragraph(title, self._styles["CoverTitle"]))
        self._story.append(Spacer(1, 1 * cm))
        if framework:
            self._story.append(Paragraph(framework, self._styles["CoverSubtitle"]))
        if customer:
            self._story.append(Paragraph(f"Prepared for: {customer}", self._styles["CoverMeta"]))
        if period:
            self._story.append(Paragraph(f"Reporting Period: {period}", self._styles["CoverMeta"]))
        self._story.append(Spacer(1, 2 * cm))
        self._story.append(Paragraph(classification, self._styles["CoverMeta"]))
        self._story.append(Paragraph(
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            self._styles["CoverMeta"]
        ))
        self._story.append(PageBreak())

    def add_section(self, heading: str, body: str = "") -> None:
        """Add a section with heading and optional body text."""
        self._story.append(Paragraph(heading, self._styles["SectionHeading"]))
        if body:
            self._story.append(Paragraph(body, self._styles["ReportBody"]))

    def add_subsection(self, heading: str, body: str = "") -> None:
        """Add a subsection."""
        self._story.append(Paragraph(heading, self._styles["SubHeading"]))
        if body:
            self._story.append(Paragraph(body, self._styles["ReportBody"]))

    def add_paragraph(self, text: str) -> None:
        self._story.append(Paragraph(text, self._styles["ReportBody"]))

    def add_kpi_table(self, rows: list[dict[str, Any]]) -> None:
        """Add a KPI table. First dict's keys become headers."""
        if not rows:
            self._story.append(Paragraph("(no data)", self._styles["ReportBody"]))
            return
        headers = list(rows[0].keys())
        data = [headers]
        for row in rows:
            data.append([str(row.get(h, "")) for h in headers])
        table = Table(data, colWidths=[16 * cm / len(headers)] * len(headers))
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0A1628")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
        ]))
        self._story.append(table)
        self._story.append(Spacer(1, 0.5 * cm))

    def add_incident_table(self, incidents: list[dict[str, Any]]) -> None:
        """Add an incident summary table."""
        if not incidents:
            self._story.append(Paragraph("No incidents recorded in this period.", self._styles["ReportBody"]))
            return
        headers = ["Date", "Severity", "MITRE", "Description", "Status"]
        data = [headers]
        for inc in incidents:
            data.append([
                str(inc.get("date", "")),
                str(inc.get("severity", "")),
                str(inc.get("mitre", "")),
                str(inc.get("description", ""))[:60],
                str(inc.get("status", "")),
            ])
        table = Table(data, colWidths=[2.5*cm, 2*cm, 2*cm, 6*cm, 2.5*cm])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0A1628")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
        ]))
        self._story.append(table)
        self._story.append(Spacer(1, 0.5 * cm))

    def add_compliance_evidence(self, evidence: list[dict[str, Any]]) -> None:
        """Add a compliance evidence appendix."""
        self.add_subsection("Compliance Evidence")
        for item in evidence:
            control_id = item.get("control_id", "")
            control_name = item.get("control_name", "")
            status = item.get("status", "")
            evidence_desc = item.get("evidence", "")
            status_color = {
                "satisfied": "green",
                "partial": "orange",
                "gap": "red",
            }.get(status.lower(), "gray")
            self._story.append(Paragraph(
                f"<b>{control_id}</b> — {control_name} "
                f"<font color='{status_color}'>[{status.upper()}]</font>",
                self._styles["ReportBody"]
            ))
            if evidence_desc:
                self._story.append(Paragraph(
                    f"Evidence: {evidence_desc}",
                    self._styles["ReportBody"]
                ))

    def add_page_break(self) -> None:
        self._story.append(PageBreak())

    def add_spacer(self, height: float = 0.5) -> None:
        self._story.append(Spacer(1, height * cm))

    def build(self) -> bytes:
        """Build the PDF and return as bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            leftMargin=2 * cm, rightMargin=2 * cm,
            topMargin=2 * cm, bottomMargin=2 * cm,
            title="SOC Compliance Report",
            author="SOC Operations Center",
        )
        doc.build(self._story)
        return buffer.getvalue()
