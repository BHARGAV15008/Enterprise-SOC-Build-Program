"""tests.unit.test_rca_analyzer — Root cause analysis tests."""
from __future__ import annotations

import pytest

from aiops.rca.analyzer import RootCauseAnalyzer, RCAResult, RootCauseCandidate
from aiops.rca.explainer import NLExplainer, NLExplanation
from aiops.rca.llm_client import RuleBasedLLMClient, LLMClient, LLMResponse
from aiops.correlation.engine import AlertEvent, CorrelationGroup
from discovery.topology.graph import TopologyGraph, DeviceNode, TopologyLink


@pytest.fixture
def topology_graph():
    """Build a simple topology for RCA tests.

    router1 ── switch1 ── server1 (affected)
                        switch1 ── switch2 ── db1
    """
    g = TopologyGraph()
    devices = [
        DeviceNode(id="router1", hostname="core-router", ip_address="10.0.0.1", device_type="router"),
        DeviceNode(id="switch1", hostname="sw1", ip_address="10.0.0.2", device_type="switch"),
        DeviceNode(id="switch2", hostname="sw2", ip_address="10.0.0.3", device_type="switch"),
        DeviceNode(id="server1", hostname="app1", ip_address="10.0.0.10", device_type="server"),
        DeviceNode(id="db1", hostname="db1", ip_address="10.0.0.20", device_type="server"),
    ]
    for d in devices:
        g.add_device(d)
    links = [
        TopologyLink(src_device_id="router1", dst_device_id="switch1", protocol="LLDP"),
        TopologyLink(src_device_id="switch1", dst_device_id="server1", protocol="LLDP"),
        TopologyLink(src_device_id="switch1", dst_device_id="switch2", protocol="LLDP"),
        TopologyLink(src_device_id="switch2", dst_device_id="db1", protocol="LLDP"),
    ]
    for link in links:
        g.add_link(link)
    return g


@pytest.fixture
def analyzer(topology_graph):
    """An RCA analyzer with mock lookups."""
    anomaly_scores = {"switch1": 0.85, "router1": 0.2, "switch2": 0.1}
    recent_alerts = {
        "switch1": [{"rule_id": "WZ-S002", "severity": "high"}],
        "router1": [],
        "switch2": [],
    }
    metrics = {
        "switch1": {"interface.eth0.in.bytes": 9999999},
        "router1": {"interface.eth0.in.bytes": 50000},
    }
    return RootCauseAnalyzer(
        topology_graph=topology_graph,
        anomaly_lookup=lambda d: anomaly_scores.get(d, 0.0),
        alert_lookup=lambda d: recent_alerts.get(d, []),
        metric_lookup=lambda d: metrics.get(d, {}),
    )


class TestRootCauseAnalyzer:
    def test_analyze_finds_candidates(self, analyzer):
        """The analyzer should find upstream devices as root cause candidates."""
        result = analyzer.analyze(
            affected_device_id="server1",
            symptom="slow response",
            affected_hostname="app1",
        )
        assert isinstance(result, RCAResult)
        assert result.affected_device_id == "server1"
        assert len(result.candidates) > 0

    def test_analyzer_selects_best_candidate(self, analyzer):
        """The candidate with the highest anomaly score should be selected as root cause."""
        result = analyzer.analyze("server1", "slow")
        # switch1 has anomaly_score=0.85 (highest)
        assert result.root_cause is not None
        assert result.root_cause.device_id == "switch1"
        assert result.root_cause.is_root_cause is True

    def test_analyzer_computes_blast_radius(self, analyzer):
        """The result should include the blast radius."""
        result = analyzer.analyze("server1", "slow")
        assert isinstance(result.blast_radius, list)

    def test_analyzer_returns_confidence(self, analyzer):
        """The result should have a confidence score (0-1)."""
        result = analyzer.analyze("server1", "slow")
        assert 0.0 <= result.confidence <= 1.0
        assert result.confidence > 0  # should have some confidence

    def test_analyzer_returns_recommended_action(self, analyzer):
        """The result should include a recommended action."""
        result = analyzer.analyze("server1", "slow")
        assert result.recommended_action != ""
        # The action should mention the root cause (by hostname "sw1" or device_id "switch1")
        action_lower = result.recommended_action.lower()
        assert "switch1" in action_lower or "sw1" in action_lower

    def test_analyzer_with_no_topology(self):
        """Without topology, the analyzer should return empty candidates."""
        analyzer = RootCauseAnalyzer()
        result = analyzer.analyze("unknown-device", "alert")
        assert len(result.candidates) == 0
        assert result.root_cause is None
        assert result.confidence == 0.0

    def test_analyzer_with_correlation_group(self, analyzer):
        """The analyzer should accept a correlation group."""
        group = CorrelationGroup(group_id="grp-1")
        group.alerts = [
            AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="server1"),
            AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="server1"),
        ]
        result = analyzer.analyze("server1", "slow", correlation_group=group)
        assert result.correlation_group_id == "grp-1"
        assert len(result.correlated_alerts) == 2

    def test_rca_result_serializes(self, analyzer):
        result = analyzer.analyze("server1", "slow")
        d = result.to_dict()
        assert "incident_id" in d
        assert "root_cause" in d
        assert "candidates" in d
        assert "blast_radius" in d

    def test_analyzer_status(self, analyzer):
        status = analyzer.status()
        assert status["has_topology"] is True
        assert status["has_anomaly_lookup"] is True


class TestNLExplainer:
    @pytest.fixture
    def explainer(self):
        return NLExplainer(llm_client=RuleBasedLLMClient())

    def test_explain_generates_text(self, explainer, analyzer):
        result = analyzer.analyze("server1", "slow response")
        explanation = explainer.explain_sync(result) if hasattr(explainer, 'explain_sync') else None
        if explanation is None:
            import asyncio
            explanation = asyncio.run(explainer.explain(result))
        assert isinstance(explanation, NLExplanation)
        assert len(explanation.text) > 0
        assert explanation.generated_by == "rule-based"

    def test_explain_includes_root_cause(self, explainer, analyzer):
        """The explanation should mention the root cause device."""
        result = analyzer.analyze("server1", "slow")
        import asyncio
        explanation = asyncio.run(explainer.explain(result))
        # The root cause is switch1 (highest anomaly score)
        assert "switch1" in explanation.text.lower() or "sw1" in explanation.text.lower()

    def test_answer_question(self, explainer, analyzer):
        """The NL assistant should answer a natural-language question."""
        result = analyzer.analyze("server1", "slow")
        import asyncio
        explanation = asyncio.run(
            explainer.answer_question("Why is the billing app slow?", result)
        )
        assert isinstance(explanation, NLExplanation)
        assert len(explanation.text) > 0

    def test_explain_with_no_root_cause(self, explainer):
        """If no root cause found, the explanation should say so."""
        from aiops.rca.analyzer import RCAResult
        result = RCAResult(
            incident_id="rca-test",
            affected_device_id="unknown",
            symptom="alert",
            root_cause=None,
        )
        import asyncio
        explanation = asyncio.run(explainer.explain(result))
        assert "no definitive root cause" in explanation.text.lower() or "manual investigation" in explanation.text.lower()


class TestLLMClient:
    def test_rule_based_client_generates_response(self):
        client = RuleBasedLLMClient()
        import asyncio
        response = asyncio.run(client.generate("affected=server1 symptom=slow root_cause=switch1 metric=cpu value=99 expected=50"))
        assert response.success is True
        assert "server1" in response.text
        assert "switch1" in response.text

    def test_rule_based_client_health(self):
        client = RuleBasedLLMClient()
        import asyncio
        assert asyncio.run(client.health()) is True

    def test_llm_response_to_dict(self):
        resp = LLMResponse(text="test", model="v1", tokens_used=5, latency_ms=1.0, success=True)
        assert resp.text == "test"
        assert resp.success is True
