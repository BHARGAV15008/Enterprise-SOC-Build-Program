"""tests.unit.test_compliance_gap — Compliance framework + gap analysis tests."""
from __future__ import annotations

import pytest

from enterprise.compliance.templates import (
    SOC2_TEMPLATE, ISO27001_TEMPLATE, NIST800_53_TEMPLATE,
    get_framework_template, list_frameworks,
)
from enterprise.compliance.gap_analyzer import GapAnalyzer, GapAnalysisResult, ComplianceGap


class TestComplianceTemplates:
    def test_soc2_has_controls(self):
        assert len(SOC2_TEMPLATE["controls"]) >= 8
        control_ids = [c["control_id"] for c in SOC2_TEMPLATE["controls"]]
        assert "CC7.1" in control_ids
        assert "A1.2" in control_ids

    def test_iso27001_has_controls(self):
        assert len(ISO27001_TEMPLATE["controls"]) >= 8
        control_ids = [c["control_id"] for c in ISO27001_TEMPLATE["controls"]]
        assert any(c.startswith("A.") for c in control_ids)

    def test_nist800_53_has_controls(self):
        assert len(NIST800_53_TEMPLATE["controls"]) >= 8
        control_ids = [c["control_id"] for c in NIST800_53_TEMPLATE["controls"]]
        assert "AC-2" in control_ids
        assert "SI-4" in control_ids

    def test_get_framework_template_known(self):
        t = get_framework_template("soc2")
        assert t["name"] == "soc2"
        assert "controls" in t

    def test_get_framework_template_unknown_returns_empty(self):
        t = get_framework_template("nonexistent")
        assert t["controls"] == []

    def test_list_frameworks(self):
        frameworks = list_frameworks()
        assert len(frameworks) == 3
        names = [f["name"] for f in frameworks]
        assert "soc2" in names
        assert "iso27001" in names
        assert "nist800-53" in names


class TestGapAnalyzer:
    @pytest.fixture
    def analyzer(self):
        return GapAnalyzer()

    def test_analyze_soc2_returns_result(self, analyzer):
        result = analyzer.analyze("soc2")
        assert isinstance(result, GapAnalysisResult)
        assert result.framework == "soc2"
        assert result.total_controls > 0

    def test_analyze_iso27001_returns_result(self, analyzer):
        result = analyzer.analyze("iso27001")
        assert result.framework == "iso27001"
        assert result.total_controls > 0

    def test_analyze_nist800_53_returns_result(self, analyzer):
        result = analyzer.analyze("nist800-53")
        assert result.framework == "nist800-53"
        assert result.total_controls > 0

    def test_satisfied_controls_counted(self, analyzer):
        """Controls with evidence providers should be marked satisfied."""
        result = analyzer.analyze("soc2")
        assert result.satisfied > 0
        assert result.satisfied + result.partial + result.gaps == result.total_controls

    def test_compliance_pct_calculated(self, analyzer):
        result = analyzer.analyze("soc2")
        assert 0 <= result.compliance_pct <= 100
        # All SOC 2 controls have evidence providers, so should be 100%
        assert result.compliance_pct == 100.0

    def test_gap_analysis_with_overrides(self):
        """Overrides should mark evidence as satisfied or gap."""
        analyzer = GapAnalyzer(evidence_overrides={"mitre_coverage": False})
        result = analyzer.analyze("soc2")
        # CC7.1 uses mitre_coverage → should be a gap
        cc71 = [d for d in result.details if d.control_id == "CC7.1"][0]
        assert cc71.status == "gap"

    def test_analyze_all_frameworks(self, analyzer):
        results = analyzer.analyze_all()
        assert len(results) == 3
        frameworks = [r.framework for r in results]
        assert "soc2" in frameworks
        assert "iso27001" in frameworks
        assert "nist800-53" in frameworks

    def test_result_to_dict(self, analyzer):
        result = analyzer.analyze("soc2")
        d = result.to_dict()
        assert "framework" in d
        assert "total_controls" in d
        assert "satisfied" in d
        assert "compliance_pct" in d
        assert "details" in d

    def test_compliance_gap_to_dict(self):
        gap = ComplianceGap(
            control_id="CC7.1",
            control_name="System Monitoring",
            description="Monitor for anomalies",
            evidence_source="mitre_coverage",
            status="satisfied",
            evidence="MITRE coverage 100%",
        )
        d = gap.to_dict()
        assert d["control_id"] == "CC7.1"
        assert d["status"] == "satisfied"

    def test_unknown_framework_returns_empty(self, analyzer):
        result = analyzer.analyze("nonexistent")
        assert result.total_controls == 0
        assert result.compliance_pct == 0.0
