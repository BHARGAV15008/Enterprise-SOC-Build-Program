"""enterprise.reporting.generator — Report generation orchestrator.

Generates PDF + CSV reports for compliance frameworks (SOC 2, ISO 27001,
NIST 800-53). Pulls data from TimescaleDB (metrics, topology, AIOps) +
Elasticsearch (alerts, incidents) + Phase 2 topology + Phase 3 AIOps.
"""
from __future__ import annotations

import csv
import hashlib
import io
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .pdf_builder import PDFBuilder
from ..compliance.templates import (
    SOC2_TEMPLATE, ISO27001_TEMPLATE, NIST800_53_TEMPLATE,
    get_framework_template,
)


@dataclass
class GeneratedReport:
    """Metadata for a generated report."""
    report_id: str
    framework: str             # soc2 | iso27001 | nist800-53
    format: str                # pdf | csv
    period_start: str
    period_end: str
    generated_by: str
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    file_path: str = ""
    file_size: int = 0
    checksum: str = ""
    status: str = "completed"

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "framework": self.framework,
            "format": self.format,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "generated_by": self.generated_by,
            "generated_at": self.generated_at,
            "file_path": self.file_path,
            "file_size": self.file_size,
            "checksum": self.checksum,
            "status": self.status,
        }


class ReportGenerator:
    """Generates compliance reports (PDF + CSV).

    Usage:
        gen = ReportGenerator(output_dir="/var/lib/soc/reports")
        report = gen.generate(
            framework="soc2",
            fmt="pdf",
            period_start="2026-10-01",
            period_end="2026-12-31",
            generated_by="admin@customer.internal",
            customer_name="HSb",
            kpis=[{"kpi": "MTTD", "target": "< 15 min", "actual": "8 min"}],
            incidents=[{"date": "2026-11-15", "severity": "Critical",
                        "mitre": "T1003.001", "description": "LSASS access", "status": "resolved"}],
            compliance_evidence=[{"control_id": "CC7.1", "control_name": "System Monitoring",
                                  "status": "satisfied", "evidence": "MITRE coverage 100%"}],
        )
        with open(report.file_path, "rb") as f:
            pdf_bytes = f.read()
    """

    def __init__(self, output_dir: str = "/tmp/soc-reports"):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def generate(
        self,
        framework: str,
        fmt: str,
        period_start: str,
        period_end: str,
        generated_by: str = "scheduler",
        customer_name: str = "",
        kpis: list[dict] | None = None,
        incidents: list[dict] | None = None,
        compliance_evidence: list[dict] | None = None,
    ) -> GeneratedReport:
        """Generate a report. Returns GeneratedReport with file_path."""
        report_id = f"rpt-{uuid.uuid4().hex[:8]}"
        kpis = kpis or []
        incidents = incidents or []
        compliance_evidence = compliance_evidence or []

        # Get the compliance template for this framework
        template = get_framework_template(framework)

        if fmt == "pdf":
            file_path = self._generate_pdf(
                report_id=report_id,
                framework=framework,
                template=template,
                period_start=period_start,
                period_end=period_end,
                customer_name=customer_name,
                kpis=kpis,
                incidents=incidents,
                compliance_evidence=compliance_evidence,
            )
        elif fmt == "csv":
            file_path = self._generate_csv(
                report_id=report_id,
                framework=framework,
                period_start=period_start,
                period_end=period_end,
                kpis=kpis,
                incidents=incidents,
                compliance_evidence=compliance_evidence,
            )
        else:
            raise ValueError(f"Unsupported format: {fmt}")

        # Compute checksum
        file_bytes = Path(file_path).read_bytes()
        checksum = hashlib.sha256(file_bytes).hexdigest()

        return GeneratedReport(
            report_id=report_id,
            framework=framework,
            format=fmt,
            period_start=period_start,
            period_end=period_end,
            generated_by=generated_by,
            file_path=str(file_path),
            file_size=len(file_bytes),
            checksum=checksum,
        )

    def _generate_pdf(
        self,
        report_id: str,
        framework: str,
        template: dict,
        period_start: str,
        period_end: str,
        customer_name: str,
        kpis: list[dict],
        incidents: list[dict],
        compliance_evidence: list[dict],
    ) -> Path:
        """Generate a PDF report."""
        builder = PDFBuilder()

        # Cover page
        builder.add_cover_page(
            title=template.get("name", "Compliance Report"),
            customer=customer_name,
            framework=template.get("full_name", framework),
            period=f"{period_start} to {period_end}",
        )

        # Executive summary
        builder.add_section(
            "1. Executive Summary",
            f"This report covers the period {period_start} to {period_end} "
            f"for the {template.get('full_name', framework)} compliance framework. "
            f"During this period, {len(incidents)} incidents were recorded and "
            f"{len(kpis)} key performance indicators were tracked."
        )

        # KPI table
        builder.add_section("2. Key Performance Indicators")
        if kpis:
            builder.add_kpi_table(kpis)
        else:
            builder.add_paragraph("No KPI data available for this period.")

        # Incident summary
        builder.add_section("3. Incident Summary")
        builder.add_incident_table(incidents)

        # Compliance evidence
        builder.add_section("4. Compliance Evidence")
        if compliance_evidence:
            builder.add_compliance_evidence(compliance_evidence)
        else:
            builder.add_paragraph("No compliance evidence mapped for this period.")

        # Footer
        builder.add_section("5. Report Metadata")
        builder.add_paragraph(f"Report ID: {report_id}")
        builder.add_paragraph(f"Generated by: {period_start}")
        builder.add_paragraph(f"Framework: {template.get('full_name', framework)}")
        builder.add_paragraph(
            "This report was generated automatically by the SOC Operations Center. "
            "It is tamper-evident: the file checksum is recorded in the audit log."
        )

        # Build PDF
        pdf_bytes = builder.build()
        file_path = self._output_dir / f"{report_id}.pdf"
        file_path.write_bytes(pdf_bytes)
        return file_path

    def _generate_csv(
        self,
        report_id: str,
        framework: str,
        period_start: str,
        period_end: str,
        kpis: list[dict],
        incidents: list[dict],
        compliance_evidence: list[dict],
    ) -> Path:
        """Generate a CSV report (KPIs + incidents + evidence in one file)."""
        file_path = self._output_dir / f"{report_id}.csv"
        with file_path.open("w", newline="") as f:
            writer = csv.writer(f)
            # Header
            writer.writerow(["Report ID", report_id])
            writer.writerow(["Framework", framework])
            writer.writerow(["Period", f"{period_start} to {period_end}"])
            writer.writerow(["Generated", datetime.now(timezone.utc).isoformat()])
            writer.writerow([])

            # KPIs
            writer.writerow(["=== KPIs ==="])
            if kpis:
                writer.writerow(kpis[0].keys())
                for row in kpis:
                    writer.writerow(row.values())
            writer.writerow([])

            # Incidents
            writer.writerow(["=== Incidents ==="])
            if incidents:
                writer.writerow(incidents[0].keys())
                for row in incidents:
                    writer.writerow(row.values())
            writer.writerow([])

            # Compliance evidence
            writer.writerow(["=== Compliance Evidence ==="])
            if compliance_evidence:
                writer.writerow(compliance_evidence[0].keys())
                for row in compliance_evidence:
                    writer.writerow(row.values())

        return file_path

    def list_reports(self, limit: int = 50) -> list[dict]:
        """List generated report files."""
        reports: list[dict] = []
        for path in sorted(self._output_dir.glob("*.pdf"), reverse=True):
            stat = path.stat()
            reports.append({
                "file_name": path.name,
                "file_size": stat.st_size,
                "generated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                "format": "pdf",
            })
        for path in sorted(self._output_dir.glob("*.csv"), reverse=True):
            stat = path.stat()
            reports.append({
                "file_name": path.name,
                "file_size": stat.st_size,
                "generated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                "format": "csv",
            })
        return reports[:limit]

    def get_report_file(self, report_id: str) -> Path | None:
        """Get the file path for a report by ID."""
        for ext in ("pdf", "csv"):
            path = self._output_dir / f"{report_id}.{ext}"
            if path.exists():
                return path
        return None

    def status(self) -> dict:
        return {
            "output_dir": str(self._output_dir),
            "reports_generated": len(list(self._output_dir.glob("*.pdf"))) + len(list(self._output_dir.glob("*.csv"))),
        }
