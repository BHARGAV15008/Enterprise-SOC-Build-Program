"""aiops.rca.explainer — NL explanation generator for RCA results.

Takes an RCAResult and generates a plain-English explanation using
the LLM client (rule-based fallback or real LLM API).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .analyzer import RCAResult, RootCauseCandidate
from .llm_client import LLMClient, RuleBasedLLMClient


@dataclass
class NLExplanation:
    """A natural-language explanation of a root cause."""
    text: str
    incident_id: str
    confidence: float
    generated_by: str          # "rule-based" | "llm"
    model: str

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "incident_id": self.incident_id,
            "confidence": round(self.confidence, 4),
            "generated_by": self.generated_by,
            "model": self.model,
        }


class NLExplainer:
    """Generates NL explanations for RCA results.

    Usage:
        explainer = NLExplainer(llm_client=RuleBasedLLMClient())
        explanation = await explainer.explain(rca_result)
        print(explanation.text)
    """

    def __init__(self, llm_client: LLMClient | None = None):
        self._llm = llm_client or RuleBasedLLMClient()

    async def explain(self, rca: RCAResult) -> NLExplanation:
        """Generate an NL explanation for an RCA result."""
        if rca.root_cause is None:
            text = (
                f"No definitive root cause found for the issue on "
                f"{rca.affected_device_hostname or rca.affected_device_id}. "
                f"Symptom: {rca.symptom}. Recommend manual investigation."
            )
            return NLExplanation(
                text=text,
                incident_id=rca.incident_id,
                confidence=0.0,
                generated_by="rule-based",
                model="none",
            )

        # Build a structured prompt for the LLM
        prompt = self._build_prompt(rca)

        # Generate via LLM
        response = await self._llm.generate(prompt, max_tokens=500)

        # Determine the generator type
        if isinstance(self._llm, RuleBasedLLMClient):
            generated_by = "rule-based"
        else:
            generated_by = "llm"

        return NLExplanation(
            text=response.text,
            incident_id=rca.incident_id,
            confidence=rca.confidence,
            generated_by=generated_by,
            model=response.model,
        )

    async def answer_question(
        self,
        question: str,
        rca: RCAResult,
    ) -> NLExplanation:
        """Answer a natural-language question about an incident.

        Example question: "Why is the billing app slow right now?"
        """
        prompt = self._build_question_prompt(question, rca)
        response = await self._llm.generate(prompt, max_tokens=500)
        if isinstance(self._llm, RuleBasedLLMClient):
            generated_by = "rule-based"
        else:
            generated_by = "llm"
        return NLExplanation(
            text=response.text,
            incident_id=rca.incident_id,
            confidence=rca.confidence,
            generated_by=generated_by,
            model=response.model,
        )

    def _build_prompt(self, rca: RCAResult) -> str:
        """Build a structured prompt for the LLM."""
        root = rca.root_cause
        if root is None:
            return f"affected={rca.affected_device_id} symptom={rca.symptom} root_cause=unknown"

        # Find the most anomalous metric
        metric_name = "unknown"
        metric_value = "unknown"
        expected_value = "normal"
        if root.metrics:
            metric_name = list(root.metrics.keys())[0]
            metric_value = str(root.metrics[metric_name])

        duration = "recently"
        correlated = str(len(rca.correlated_alerts))
        recommendation = rca.recommended_action

        prompt = (
            f"affected={rca.affected_device_hostname or rca.affected_device_id} "
            f"symptom={rca.symptom} "
            f"root_cause={root.hostname or root.device_id} "
            f"metric={metric_name} "
            f"value={metric_value} "
            f"expected={expected_value} "
            f"duration={duration} "
            f"correlated_alerts={correlated} "
            f"recommendation={recommendation}"
        )
        return prompt

    def _build_question_prompt(self, question: str, rca: RCAResult) -> str:
        """Build a prompt that includes the user's question + RCA context."""
        base_prompt = self._build_prompt(rca)
        return f"question={question} {base_prompt}"
