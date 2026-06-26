#!/usr/bin/env python3

from __future__ import annotations

import ssl
from unittest.mock import Mock, patch

from src.llm.cloud_dog_llm_compat import build_httpx_verify_value
from src.llm.llm_manager import LLMManager
import pytest
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_manager_connects_via_cloud_dog_llm_adapter():
    config = {
        "llm": {
            "provider": "ollama",
            "model": "qwen3:14b",
            "base_url": "https://llm.example.com",
        }
    }

    fake_adapter = Mock()
    fake_adapter.invoke.return_value = Mock(content="OK")

    with patch("src.llm.llm_manager.create_sync_invoke_adapter", return_value=fake_adapter) as factory:
        manager = LLMManager(config)
        assert manager.connect() is True

    factory.assert_called_once_with(config)
    assert manager.llm is fake_adapter
    assert manager.get_llm() is fake_adapter
    assert manager.get_provider() == "ollama"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_llm_manager_initialize_is_legacy_alias_for_connect():
    config = {
        "llm": {
            "provider": "openrouter",
            "model": "openai/gpt-4o-mini",
            "base_url": "https://openrouter.ai/api/v1",
        }
    }

    fake_adapter = Mock()
    fake_adapter.invoke.return_value = Mock(content="OK")

    with patch("src.llm.llm_manager.create_sync_invoke_adapter", return_value=fake_adapter):
        manager = LLMManager(config)
        assert manager.initialize() is True
        assert manager.provider == "openrouter"
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_build_httpx_verify_value_returns_explicit_ssl_context():
    verify = build_httpx_verify_value(ignore_tls=False)
    assert isinstance(verify, ssl.SSLContext)
    assert verify.verify_mode == ssl.CERT_REQUIRED
    assert verify.check_hostname is True
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_build_httpx_verify_value_disables_tls_when_requested():
    assert build_httpx_verify_value(ignore_tls=True) is False
