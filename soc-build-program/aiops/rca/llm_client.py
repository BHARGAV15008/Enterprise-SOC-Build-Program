"""aiops.rca.llm_client — Pluggable LLM client for NL explanation generation.

Supports:
  1. Rule-based fallback (template-based, zero dependencies)
  2. Real LLM API (when available — uses z-ai-web-dev-sdk)

The rule-based fallback generates structured NL explanations from templates
based on the root cause type. The real LLM client (when configured) produces
more natural-language explanations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMResponse:
    """Response from the LLM client."""
    text: str
    model: str
    tokens_used: int = 0
    latency_ms: float = 0.0
    success: bool = True
    error: str | None = None


class LLMClient:
    """Abstract LLM client interface."""

    async def generate(self, prompt: str, max_tokens: int = 500) -> LLMResponse:
        raise NotImplementedError

    async def health(self) -> bool:
        raise NotImplementedError


class RuleBasedLLMClient(LLMClient):
    """Rule-based fallback LLM client (no external API).

    Uses template-based generation. Suitable for testing and offline environments.
    Produces structured NL explanations from the RCA data.
    """

    def __init__(self):
        self._model = "rule-based-v1"

    async def generate(self, prompt: str, max_tokens: int = 500) -> LLMResponse:
        """Generate a response by matching the prompt against known patterns.

        The prompt should contain structured RCA data in a specific format.
        This client extracts the key fields and generates a template-based explanation.
        """
        # Parse the prompt for structured data
        # Expected format: "RCA: affected=<device> symptom=<symptom> root_cause=<device>
        #   metric=<metric> value=<value> expected=<expected> duration=<duration>
        #   correlated_alerts=<count> recommendation=<action>"
        fields = self._parse_prompt(prompt)
        text = self._generate_explanation(fields)
        return LLMResponse(
            text=text,
            model=self._model,
            tokens_used=len(text.split()),
            latency_ms=1.0,
            success=True,
        )

    def _parse_prompt(self, prompt: str) -> dict[str, str]:
        """Extract key=value pairs from the prompt."""
        fields: dict[str, str] = {}
        for part in prompt.split():
            if "=" in part:
                key, _, value = part.partition("=")
                fields[key] = value
        # Also check for multi-word descriptions
        if "question=" in prompt:
            # Extract the question (may contain spaces)
            start = prompt.index("question=") + len("question=")
            rest = prompt[start:]
            # Find the next field or end of string
            next_field = rest.find(" affected=")
            if next_field == -1:
                next_field = len(rest)
            fields["question"] = rest[:next_field].strip()
        return fields

    def _generate_explanation(self, fields: dict[str, str]) -> str:
        """Generate a natural-language explanation from the extracted fields."""
        question = fields.get("question", "")
        affected = fields.get("affected", "the device")
        symptom = fields.get("symptom", "issues")
        root_cause = fields.get("root_cause", "unknown")
        metric = fields.get("metric", "a metric")
        value = fields.get("value", "unknown")
        expected = fields.get("expected", "normal")
        duration = fields.get("duration", "recently")
        correlated = fields.get("correlated_alerts", "0")
        recommendation = fields.get("recommendation", "investigate further")

        if question:
            return (
                f"Based on your question '{question}':\n\n"
                f"The {affected} is experiencing {symptom} because {root_cause} "
                f"is showing anomalous behavior. The {metric} on {root_cause} "
                f"is currently {value} (normally {expected}), which started {duration}. "
                f"There are {correlated} correlated alerts in the same time window. "
                f"Recommendation: {recommendation}."
            )
        else:
            return (
                f"Root Cause Analysis:\n\n"
                f"The affected device ({affected}) is experiencing {symptom}. "
                f"The root cause is {root_cause}, where the {metric} is {value} "
                f"(expected: {expected}), starting {duration}. "
                f"{correlated} correlated alerts fired in the same window. "
                f"Recommended action: {recommendation}."
            )

    async def health(self) -> bool:
        return True


class RealLLMClient(LLMClient):
    """Real LLM client using z-ai-web-dev-sdk.

    This client is used when a real LLM API is available. It calls the
    z-ai-web-dev-sdk to generate natural-language explanations.

    Usage (in production):
        client = RealLLMClient(api_key="...")
        response = await client.generate("Explain why server X is slow...")
    """

    def __init__(self, api_key: str | None = None, model: str = "glm-4"):
        self._api_key = api_key
        self._model = model
        self._client = None

    async def _ensure_client(self) -> None:
        if self._client is not None:
            return
        try:
            # Try to import z-ai-web-dev-sdk
            from zai import ZaiClient
            self._client = ZaiClient()
        except ImportError:
            # Fall back to rule-based
            pass

    async def generate(self, prompt: str, max_tokens: int = 500) -> LLMResponse:
        await self._ensure_client()
        if self._client is None:
            # Fall back to rule-based
            fallback = RuleBasedLLMClient()
            return await fallback.generate(prompt, max_tokens)
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": "You are a network operations expert. "
                     "Generate concise, actionable root cause explanations for SOC analysts."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=max_tokens,
            )
            text = response.choices[0].message.content
            return LLMResponse(
                text=text,
                model=self._model,
                tokens_used=response.usage.total_tokens,
                latency_ms=0.0,
                success=True,
            )
        except Exception as e:
            # Fall back to rule-based on error
            fallback = RuleBasedLLMClient()
            result = await fallback.generate(prompt, max_tokens)
            result.error = str(e)
            return result

    async def health(self) -> bool:
        await self._ensure_client()
        return self._client is not None
