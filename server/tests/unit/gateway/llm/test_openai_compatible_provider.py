from unittest.mock import patch

import pytest
import requests

from app.gateway.llm.openai_compatible_provider import OpenAICompatibleProvider


@pytest.mark.parametrize("temperature", [None, 0.0, 0.7])
def test_chat_posts_complete_history(temperature):
    provider = OpenAICompatibleProvider(
        "test", "http://test/v1/", "test-model", 0.3, 12
    )
    history = [
        {"role": "system", "content": "Japanese tutor"},
        {"role": "user", "content": "こんにちは"},
        {"role": "assistant", "content": "はじめまして"},
        {"role": "user", "content": "元気？"},
    ]
    with patch("requests.post") as post:
        post.return_value.json.return_value = {
            "choices": [{"message": {"content": "元気だよ"}}]
        }
        assert provider.chat(history, 100, temperature=temperature) == "元気だよ"
        post.assert_called_once_with(
            "http://test/v1/chat/completions",
            json={
                "model": "test-model",
                "messages": history,
                "temperature": 0.3 if temperature is None else temperature,
                "max_tokens": 100,
                "stream": False,
            },
            headers={},
            timeout=12,
        )


def test_chat_returns_none_on_transport_failure():
    provider = OpenAICompatibleProvider("test", "http://test/v1", "test-model", 0.3, 12)
    with patch("requests.post", side_effect=requests.Timeout):
        assert provider.chat([{"role": "user", "content": "こんにちは"}], 100) is None
