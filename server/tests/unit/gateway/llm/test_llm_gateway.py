from unittest.mock import MagicMock, patch

import pytest

from app.gateway.llm import llm_gateway
from app.gateway.llm.configured_llm_gateway import ConfiguredLLMGateway
from app.gateway.llm.llm_message import LLMMessage
from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.gateway.llm.llm_provider_settings import LLMProviderSettings
from app.module.config.llm_config import LLMProviderType


def test_configured_adapter_translates_typed_chat():
    provider = MagicMock()
    config = MagicMock(provider=LLMProviderType.MLX, temperature=0.8)
    gateway = ConfiguredLLMGateway(provider, config)
    messages = [LLMMessage("user", "こんにちは")]

    assert gateway.chat(messages, 100) is provider.chat.return_value
    provider.chat.assert_called_once_with(
        [{"role": "user", "content": "こんにちは"}], 100, temperature=0.3
    )
    assert ConfiguredLLMGateway(None, config).chat(messages, 100) is None


@patch("app.gateway.llm.llm_gateway.llm_provider")
def test_chat_delegates_to_provider(mock_provider, monkeypatch):
    monkeypatch.setattr(
        llm_gateway, "llm_config", MagicMock(provider=LLMProviderType.OLLAMA)
    )
    messages = [{"role": "user", "content": "こんにちは"}]
    mock_provider.chat.return_value = "はじめまして"

    assert llm_gateway.chat(messages, 100) == "はじめまして"
    mock_provider.chat.assert_called_once_with(messages, 100)


@patch("app.gateway.llm.llm_gateway.llm_provider", None)
def test_chat_without_provider():
    assert llm_gateway.chat([{"role": "user", "content": "こんにちは"}], 100) is None


@pytest.mark.parametrize(
    ("provider", "temperature", "expected"),
    [(LLMProviderType.MLX, 0.7, 0.3), (LLMProviderType.MLX, 0.1, 0.1)],
)
def test_mlx_tutor_respects_configured_temperature_below_cap(
    monkeypatch, provider, temperature, expected
):
    mock_provider = MagicMock()
    monkeypatch.setattr(llm_gateway, "llm_provider", mock_provider)
    monkeypatch.setattr(
        llm_gateway, "llm_config", MagicMock(provider=provider, temperature=temperature)
    )
    messages = [{"role": "user", "content": "こんにちは"}]

    llm_gateway.chat(messages, 100)

    mock_provider.chat.assert_called_once_with(messages, 100, temperature=expected)


@patch("app.gateway.llm.llm_gateway.llm_provider")
def test_generate_success(mock_provider):
    # Setup
    mock_provider.generate.return_value = "Success response"
    prompt = "Hello"
    system_prompt = "You are a helpful assistant"
    max_tokens = 100

    # Execute
    result = llm_gateway.generate(prompt, system_prompt, max_tokens)

    # Assert
    assert result == "Success response"
    mock_provider.generate.assert_called_once_with(prompt, system_prompt, max_tokens)


@patch("app.gateway.llm.llm_gateway.llm_provider")
def test_generate_failure(mock_provider):
    # Setup: Provider returns None on failure
    mock_provider.generate.return_value = None

    # Execute
    result = llm_gateway.generate("prompt", "system", 10)

    # Assert
    assert result is None
    mock_provider.generate.assert_called_once()


@patch("app.gateway.llm.llm_gateway.llm_provider")
def test_is_available(mock_provider):
    # Test True
    mock_provider.is_loaded.return_value = True
    assert llm_gateway.is_available() is True

    # Test False
    mock_provider.is_loaded.return_value = False
    assert llm_gateway.is_available() is False


@patch("app.gateway.llm.llm_gateway.llm_config")
@patch("app.gateway.llm.llm_gateway.llm_provider")
def test_get_provider_info(mock_provider, mock_config):
    # Setup mock data
    mock_config.provider = LLMProviderType.MLX
    mock_provider.is_loaded.return_value = True

    mock_config.temperature = 0.7
    mock_config.max_tokens = 2048
    mock_config.timeout = 30

    # Execute
    info = llm_gateway.get_provider_info()

    # Assert
    assert info == LLMProviderInfo(
        LLMProviderType.MLX, True, LLMProviderSettings(0.7, 2048, 30)
    )


@patch("app.gateway.llm.llm_gateway.llm_config")
@patch("app.gateway.llm.llm_gateway.llm_provider", None)
def test_provider_info_for_none_mode(mock_config):
    mock_config.provider = LLMProviderType.NONE
    info = llm_gateway.get_provider_info()
    assert info.provider is LLMProviderType.NONE
    assert info.available is False
