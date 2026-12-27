from unittest.mock import patch

import pytest
import requests

from app.gateway.llm import llm_gateway
from app.module.config.llm_config import LLMConfig
from app.module.llm_module import _create_llm_provider


@pytest.mark.parametrize(
    ("provider", "settings", "base_url", "model", "headers", "chat_template_kwargs"),
    [
        (
            "mlx",
            {"LLM_SERVER_URL": "http://mlx:8080/v1/", "LLM_MODEL_NAME": "mlx-model"},
            "http://mlx:8080/v1",
            "mlx-model",
            {},
            {"enable_thinking": False},
        ),
        (
            "ollama",
            {"OLLAMA_SERVER_URL": "http://ollama:11434/v1", "OLLAMA_MODEL": "qwen3:8b"},
            "http://ollama:11434/v1",
            "qwen3:8b",
            {},
            None,
        ),
        (
            "openrouter",
            {
                "OPENROUTER_BASE_URL": "https://example.com/api/v1",
                "OPENROUTER_API_KEY": "test",
                "OPENROUTER_MODEL": "org/cloud-model",
            },
            "https://example.com/api/v1",
            "org/cloud-model",
            {"Authorization": "Bearer test"},
            None,
        ),
    ],
)
def test_configured_provider_serves_chat(
    client,
    monkeypatch,
    provider,
    settings,
    base_url,
    model,
    headers,
    chat_template_kwargs,
):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    config = LLMConfig({"llm": {"temperature": 0.3, "timeout": 12}})
    monkeypatch.setattr(llm_gateway, "llm_config", config)
    monkeypatch.setattr(llm_gateway, "llm_provider", _create_llm_provider(config))

    with patch("requests.post") as post, patch("requests.get") as get:
        post.return_value.json.return_value = {
            "choices": [{"message": {"content": "こんにちは"}}]
        }
        get.return_value.status_code = 200
        status = client.get("/api/llm/status").json()
        response = client.post(
            "/api/llm/generate",
            json={"prompt": "Hello", "system_prompt": "Translate", "max_tokens": 40},
        )

        assert status["provider"] == provider
        assert status["available"] is True
        assert response.status_code == 200
        assert response.json() == {"response": "こんにちは"}
        get.assert_called_once_with(f"{base_url}/models", headers=headers, timeout=2)
        expected_payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Translate"},
                {"role": "user", "content": "Hello"},
            ],
            "temperature": 0.3,
            "max_tokens": 40,
            "stream": False,
        }
        if chat_template_kwargs is not None:
            expected_payload["chat_template_kwargs"] = chat_template_kwargs
        post.assert_called_once_with(
            f"{base_url}/chat/completions",
            json=expected_payload,
            headers=headers,
            timeout=12,
        )

        post.return_value.json.return_value = {
            "choices": [{"message": {"content": "A bright, excited voice."}}]
        }
        suggestion = client.post("/api/llm/describe", json={"text": "日本に行くぞ！"})
        assert suggestion.status_code == 200
        assert suggestion.json() == {"description": "A bright, excited voice."}
        assert post.call_args.args == (f"{base_url}/chat/completions",)
        assert post.call_args.kwargs["headers"] == headers
        request = post.call_args.kwargs["json"]
        assert request["model"] == model
        assert request.get("chat_template_kwargs") == chat_template_kwargs
        assert request["messages"][0]["role"] == "system"
        assert "Qwen3-TTS VoiceDesign" in request["messages"][0]["content"]
        user_message = request["messages"][1]
        assert user_message["role"] == "user"
        assert "日本に行くぞ！" in user_message["content"]
        assert user_message["content"].endswith(
            "Return only the voice description in English."
        )

        get.side_effect = requests.ConnectionError
        post.side_effect = requests.ConnectionError
        status = client.get("/api/llm/status").json()
        assert status["provider"] == provider
        assert status["available"] is False
        assert (
            client.post("/api/llm/generate", json={"prompt": "Hello"}).status_code
            == 500
        )
