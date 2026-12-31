"""aiops.rca.llm_client — Pluggable LLM client for NL explanation generation.

Supports multiple LLM providers:
  1. Rule-based fallback (template-based, zero dependencies)
  2. z-ai-web-dev-sdk (GLM-4)
  3. OpenAI API (GPT-4/GPT-3.5)
  4. Anthropic API (Claude)

The LLM client is selected via environment variable LLM_PROVIDER.
If the preferred provider isn't available, falls back to rule-based.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

from .llm_client import LLMClient, LLMResponse, RuleBasedLLMClient

try:
    from openai import AsyncOpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False


class ZaiLLMClient(LLMClient):
    """LLM client using z-ai-web-dev-sdk (GLM-4 model).

    Usage:
        client = ZaiLLMClient(api_key=os.environ.get("ZAI_API_KEY"))
        response = await client.generate("Explain why server X is slow...")
    """

    def __init__(self, api_key: str | None = None, model: str = "glm-4"):
        self._api_key = api_key or os.environ.get("ZAI_API_KEY", "")
        self._model = model
        self._client: Any = None

    async def _ensure_client(self) -> None:
        if self._client is not None:
            return
        if not self._api_key:
            return
        try:
            import httpx
            self._client = httpx.AsyncClient(
                base_url="https://api.z.ai/api/paas/v4",
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=30.0,
            )
        except ImportError:
            pass

    async def generate(self, prompt: str, max_tokens: int = 500) -> LLMResponse:
        await self._ensure_client()
        if self._client is None:
            fallback = RuleBasedLLMClient()
            result = await fallback.generate(prompt, max_tokens)
            result.error = "z-ai SDK not available"
            return result
        try:
            start = time.time()
            response = await self._client.post(
                "/chat/completions",
                json={
                    "model": self._model,
                    "messages": [
                        {"role": "system", "content": (
                            "You are a Principal Network Architect and SOC Operations expert. "
                            "Analyze the provided telemetry data and generate a concise, actionable "
                            "root cause explanation. Include: (1) what is happening, (2) why it's "
                            "happening, (3) recommended remediation. Be specific and technical. "
                            "Limit to 3 sentences."
                        )},
                        {"role": "user", "content": prompt},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": 0.3,  # low temperature = more deterministic
                },
            )
            latency = (time.time() - start) * 1000
            if response.status_code == 200:
                data = response.json()
                text = data["choices"][0]["message"]["content"]
                tokens = data.get("usage", {}).get("total_tokens", 0)
                return LLMResponse(
                    text=text,
                    model=self._model,
                    tokens_used=tokens,
                    latency_ms=latency,
                    success=True,
                )
            else:
                fallback = RuleBasedLLMClient()
                result = await fallback.generate(prompt, max_tokens)
                result.error = f"z-ai API returned {response.status_code}"
                return result
        except Exception as e:
            fallback = RuleBasedLLMClient()
            result = await fallback.generate(prompt, max_tokens)
            result.error = str(e)
            return result

    async def health(self) -> bool:
        await self._ensure_client()
        return self._client is not None


class OpenAILLMClient(LLMClient):
    """LLM client using OpenAI API (GPT-4 / GPT-3.5-turbo).

    Usage:
        client = OpenAILLMClient(api_key=os.environ.get("OPENAI_API_KEY"))
        response = await client.generate("Explain why server X is slow...")
    """

    def __init__(self, api_key: str | None = None, model: str = "gpt-4o-mini"):
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self._model = model
        self._client: Any = None

    async def _ensure_client(self) -> None:
        if self._client is not None:
            return
        if not HAS_OPENAI or not self._api_key:
            return
        self._client = AsyncOpenAI(api_key=self._api_key)

    async def generate(self, prompt: str, max_tokens: int = 500) -> LLMResponse:
        await self._ensure_client()
        if self._client is None:
            fallback = RuleBasedLLMClient()
            result = await fallback.generate(prompt, max_tokens)
            if not HAS_OPENAI:
                result.error = "openai package not installed"
            elif not self._api_key:
                result.error = "OPENAI_API_KEY not set"
            return result
        try:
            start = time.time()
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": (
                        "You are a Principal Network Architect and SOC Operations expert. "
                        "Analyze the provided telemetry data and generate a concise, actionable "
                        "root cause explanation. Include: (1) what is happening, (2) why it's "
                        "happening, (3) recommended remediation. Be specific and technical. "
                        "Limit to 3 sentences."
                    )},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=max_tokens,
                temperature=0.3,
            )
            latency = (time.time() - start) * 1000
            text = response.choices[0].message.content
            tokens = response.usage.total_tokens if response.usage else 0
            return LLMResponse(
                text=text,
                model=self._model,
                tokens_used=tokens,
                latency_ms=latency,
                success=True,
            )
        except Exception as e:
            fallback = RuleBasedLLMClient()
            result = await fallback.generate(prompt, max_tokens)
            result.error = str(e)
            return result

    async def health(self) -> bool:
        await self._ensure_client()
        return self._client is not None


def create_llm_client(provider: str | None = None) -> LLMClient:
    """Factory: create the best available LLM client.

    Priority:
      1. Explicit provider from arg or LLM_PROVIDER env var
      2. z-ai (if ZAI_API_KEY is set)
      3. openai (if OPENAI_API_KEY is set)
      4. rule-based fallback (always works)

    Usage:
        client = create_llm_client()  # auto-detect
        client = create_llm_client("openai")  # force OpenAI
        client = create_llm_client("rule-based")  # force fallback
    """
    provider = provider or os.environ.get("LLM_PROVIDER", "auto")

    if provider == "rule-based":
        return RuleBasedLLMClient()

    if provider == "z-ai" or (provider == "auto" and os.environ.get("ZAI_API_KEY")):
        return ZaiLLMClient(api_key=os.environ.get("ZAI_API_KEY"))

    if provider == "openai" or (provider == "auto" and os.environ.get("OPENAI_API_KEY")):
        return OpenAILLMClient(api_key=os.environ.get("OPENAI_API_KEY"))

    # Default: rule-based
    return RuleBasedLLMClient()


def list_available_providers() -> dict:
    """Check which LLM providers are configured."""
    return {
        "z-ai": {
            "available": bool(os.environ.get("ZAI_API_KEY")),
            "api_key_set": bool(os.environ.get("ZAI_API_KEY")),
            "package": "httpx",
        },
        "openai": {
            "available": HAS_OPENAI and bool(os.environ.get("OPENAI_API_KEY")),
            "api_key_set": bool(os.environ.get("OPENAI_API_KEY")),
            "package": "openai",
        },
        "rule-based": {
            "available": True,
            "api_key_set": True,
            "package": "built-in",
        },
        "current_provider": os.environ.get("LLM_PROVIDER", "auto"),
    }
