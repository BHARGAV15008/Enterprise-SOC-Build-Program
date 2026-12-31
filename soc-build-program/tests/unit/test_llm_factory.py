"""tests.unit.test_llm_factory — LLM client factory + provider tests."""
from __future__ import annotations

import os

import pytest

from aiops.rca.llm_factory import (
    create_llm_client, list_available_providers,
    ZaiLLMClient, OpenAILLMClient,
)
from aiops.rca.llm_client import RuleBasedLLMClient, LLMClient, LLMResponse


class TestCreateLLMClient:
    def test_create_rule_based_explicit(self):
        client = create_llm_client("rule-based")
        assert isinstance(client, RuleBasedLLMClient)

    def test_create_auto_defaults_to_rule_based(self, monkeypatch):
        """Without any API keys, should default to rule-based."""
        monkeypatch.delenv("ZAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        client = create_llm_client()
        assert isinstance(client, RuleBasedLLMClient)

    def test_create_zai_when_key_available(self, monkeypatch):
        monkeypatch.setenv("ZAI_API_KEY", "test-zai-key")
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        client = create_llm_client()
        assert isinstance(client, ZaiLLMClient)

    def test_create_openai_when_key_available(self, monkeypatch):
        monkeypatch.delenv("ZAI_API_KEY", raising=False)
        monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
        client = create_llm_client()
        assert isinstance(client, OpenAILLMClient)

    def test_zai_takes_priority_over_openai(self, monkeypatch):
        """When both keys are set, z-ai should be preferred."""
        monkeypatch.setenv("ZAI_API_KEY", "test-zai-key")
        monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
        client = create_llm_client()
        assert isinstance(client, ZaiLLMClient)

    def test_all_clients_are_llm_client_subclass(self):
        """All providers must implement the LLMClient interface."""
        assert issubclass(RuleBasedLLMClient, LLMClient)
        assert issubclass(ZaiLLMClient, LLMClient)
        assert issubclass(OpenAILLMClient, LLMClient)


class TestRuleBasedClient:
    @pytest.mark.asyncio
    async def test_generates_explanation(self):
        client = RuleBasedLLMClient()
        response = await client.generate(
            "affected=server1 symptom=slow root_cause=switch1 metric=cpu value=95 expected=40"
        )
        assert response.success is True
        assert "server1" in response.text
        assert "switch1" in response.text

    @pytest.mark.asyncio
    async def test_health_always_true(self):
        client = RuleBasedLLMClient()
        assert await client.health() is True


class TestZaiLLMClient:
    @pytest.mark.asyncio
    async def test_falls_back_without_api_key(self):
        """Without an API key, z-ai client should fall back to rule-based."""
        client = ZaiLLMClient(api_key=None)
        response = await client.generate("test prompt")
        assert response.success is True  # fallback succeeds
        assert response.error is not None  # but with an error note

    @pytest.mark.asyncio
    async def test_health_false_without_key(self):
        client = ZaiLLMClient(api_key=None)
        assert await client.health() is False


class TestOpenAILLMClient:
    @pytest.mark.asyncio
    async def test_falls_back_without_api_key(self):
        client = OpenAILLMClient(api_key=None)
        response = await client.generate("test prompt")
        assert response.success is True  # fallback succeeds
        assert response.error is not None

    @pytest.mark.asyncio
    async def test_health_false_without_key(self):
        client = OpenAILLMClient(api_key=None)
        assert await client.health() is False


class TestListProviders:
    def test_list_providers_returns_dict(self, monkeypatch):
        monkeypatch.delenv("ZAI_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        providers = list_available_providers()
        assert isinstance(providers, dict)
        assert "z-ai" in providers
        assert "openai" in providers
        assert "rule-based" in providers
        assert providers["rule-based"]["available"] is True

    def test_list_providers_detects_keys(self, monkeypatch):
        monkeypatch.setenv("ZAI_API_KEY", "test-key")
        providers = list_available_providers()
        assert providers["z-ai"]["available"] is True
        assert providers["z-ai"]["api_key_set"] is True


class TestLLMResponse:
    def test_response_serialization(self):
        resp = LLMResponse(
            text="test explanation",
            model="glm-4",
            tokens_used=42,
            latency_ms=150.0,
            success=True,
        )
        assert resp.text == "test explanation"
        assert resp.model == "glm-4"
        assert resp.tokens_used == 42
        assert resp.success is True
