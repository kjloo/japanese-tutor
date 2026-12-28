from unittest.mock import patch

import pytest

from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.gateway.llm.llm_provider_settings import LLMProviderSettings
from app.service.llm import llm_service
from tests.fakes.fake_llm_gateway import FakeLLMGateway


def test_prompt_uses_injected_gateway():
    gateway = FakeLLMGateway("猫")
    assert llm_service.LLMService(gateway).prompt_llm("Cat", "Translate", 20) == "猫"
    assert gateway.calls == [("Cat", "Translate", 20)]
    assert llm_service.LLMService(gateway).get_llm_status() == LLMProviderInfo(
        "fake", True, LLMProviderSettings(0.7, 2048, 30)
    )


def test_injected_gateway_preserves_empty_response_and_reports_missing_response():
    gateway = FakeLLMGateway("")
    service = llm_service.LLMService(gateway)
    assert service.prompt_llm("Hello", "System", 100) == ""
    gateway.response = None
    with pytest.raises(
        llm_service.ServiceError, match="LLM provider returned no response"
    ):
        service.prompt_llm("Hello", "System", 100)


@patch("app.service.llm.llm_service.llm_gateway")
def test_prompt_llm_calls_gateway(mock_gateway):
    # Setup mock return value
    mock_gateway.generate.return_value = "こんにちは！"

    # Execute
    response = llm_service.prompt_llm(
        user_prompt="Hello", system_prompt="You are helpful", max_tokens=100
    )

    # Assertions
    assert response == "こんにちは！"
    mock_gateway.generate.assert_called_once_with(
        prompt="Hello", system_prompt="You are helpful", max_tokens=100
    )


@patch("app.service.llm.llm_service.llm_gateway")
def test_prompt_llm_raises_exception_on_none(mock_gateway):
    # Setup gateway to return None
    mock_gateway.generate.return_value = None

    # Execute and Assert
    with pytest.raises(Exception, match="LLM provider returned no response"):
        llm_service.prompt_llm("Hello", "System", 100)


@patch("app.service.llm.llm_service.llm_gateway")
def test_get_llm_status(mock_gateway):
    # Setup mock status data
    expected_status = LLMProviderInfo("fake", True, LLMProviderSettings(0.7, 2048, 30))
    mock_gateway.get_provider_info.return_value = expected_status

    status = llm_service.get_llm_status()

    assert status == expected_status
    mock_gateway.get_provider_info.assert_called_once()
