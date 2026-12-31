"""tests.unit.test_report_generator — PDF + CSV report generation tests."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from enterprise.reporting.generator import ReportGenerator, GeneratedReport
from enterprise.reporting.pdf_builder import PDFBuilder


@pytest.fixture
def generator(tmp_path):
    return ReportGenerator(output_dir=str(tmp_path))


class TestPDFBuilder:
    def test_build_empty_pdf(self):
        builder = PDFBuilder()
        pdf_bytes = builder.build()
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"  # PDF magic number

    def test_build_pdf_with_cover_page(self):
        builder = PDFBuilder()
        builder.add_cover_page(
            title="SOC 2 Q4 2026 Report",
            customer="HSb",
            framework="SOC 2 Type II",
            period="2026-10-01 to 2026-12-31",
        )
        pdf_bytes = builder.build()
        assert len(pdf_bytes) > 1000  # should be a substantial PDF

    def test_build_pdf_with_sections(self):
        builder = PDFBuilder()
        builder.add_cover_page(title="Test Report")
        builder.add_section("Executive Summary", "This is a test report.")
        builder.add_section("KPIs")
        builder.add_kpi_table([
            {"KPI": "MTTD", "Target": "< 15 min", "Actual": "8 min"},
            {"KPI": "MTTR", "Target": "< 60 min", "Actual": "42 min"},
        ])
        builder.add_section("Incidents")
        builder.add_incident_table([
            {"date": "2026-11-15", "severity": "Critical", "mitre": "T1003.001",
             "description": "LSASS access detected", "status": "resolved"},
        ])
        builder.add_section("Compliance Evidence")
        builder.add_compliance_evidence([
            {"control_id": "CC7.1", "control_name": "System Monitoring",
             "status": "satisfied", "evidence": "MITRE coverage 100%"},
        ])
        pdf_bytes = builder.build()
        assert len(pdf_bytes) > 2000


class TestReportGenerator:
    def test_generate_pdf_report(self, generator):
        report = generator.generate(
            framework="soc2",
            fmt="pdf",
            period_start="2026-10-01",
            period_end="2026-12-31",
            customer_name="HSb",
            kpis=[{"kpi": "MTTD", "target": "< 15 min", "actual": "8 min"}],
            incidents=[{"date": "2026-11-15", "severity": "Critical",
                        "mitre": "T1003.001", "description": "LSASS access", "status": "resolved"}],
            compliance_evidence=[{"control_id": "CC7.1", "control_name": "System Monitoring",
                                  "status": "satisfied", "evidence": "MITRE coverage 100%"}],
        )
        assert isinstance(report, GeneratedReport)
        assert report.framework == "soc2"
        assert report.format == "pdf"
        assert report.file_path.endswith(".pdf")
        assert Path(report.file_path).exists()
        assert report.file_size > 0
        assert report.checksum != ""
        assert report.status == "completed"

    def test_generate_csv_report(self, generator):
        report = generator.generate(
            framework="iso27001",
            fmt="csv",
            period_start="2026-10-01",
            period_end="2026-12-31",
            kpis=[{"kpi": "MTTD", "actual": "8 min"}],
            incidents=[{"date": "2026-11-15", "severity": "High"}],
            compliance_evidence=[{"control_id": "A.8.16", "status": "satisfied"}],
        )
        assert report.format == "csv"
        assert report.file_path.endswith(".csv")
        assert Path(report.file_path).exists()
        # Verify CSV content
        content = Path(report.file_path).read_text()
        assert "SOC2" not in content  # shouldn't have soc2 for iso27001
        assert "ISO27001" in content.upper() or "iso27001" in content
        assert "KPI" in content or "kpi" in content
        assert "Incident" in content or "incident" in content.lower()

    def test_generate_invalid_format_raises(self, generator):
        with pytest.raises(ValueError):
            generator.generate(
                framework="soc2", fmt="docx",
                period_start="2026-10-01", period_end="2026-12-31",
            )

    def test_list_reports(self, generator):
        # Generate 2 reports
        generator.generate(framework="soc2", fmt="pdf",
                          period_start="2026-10-01", period_end="2026-12-31")
        generator.generate(framework="iso27001", fmt="csv",
                          period_start="2026-10-01", period_end="2026-12-31")
        reports = generator.list_reports()
        assert len(reports) >= 2

    def test_get_report_file(self, generator):
        report = generator.generate(framework="soc2", fmt="pdf",
                                    period_start="2026-10-01", period_end="2026-12-31")
        file_path = generator.get_report_file(report.report_id)
        assert file_path is not None
        assert file_path.exists()

    def test_get_nonexistent_report_returns_none(self, generator):
        file_path = generator.get_report_file("nonexistent-id")
        assert file_path is None

    def test_generated_report_to_dict(self, generator):
        report = generator.generate(framework="soc2", fmt="pdf",
                                    period_start="2026-10-01", period_end="2026-12-31")
        d = report.to_dict()
        assert d["report_id"] == report.report_id
        assert d["framework"] == "soc2"
        assert d["format"] == "pdf"
        assert "file_path" in d
        assert "checksum" in d
