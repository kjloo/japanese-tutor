from unittest.mock import Mock

import pytest

from app.service.llm import translation_service


def test_translate_sentence(client, monkeypatch):
    chat = Mock(return_value=" The cat sleeps. ")
    monkeypatch.setattr(translation_service.llm_gateway, "chat", chat)

    response = client.post("/api/llm/translate", json={"text": "猫が寝る。"})

    assert response.status_code == 200
    assert response.json() == {"translation": "The cat sleeps."}


@pytest.mark.parametrize("payload", [{}, {"text": 7}, {"text": " \t　"}])
def test_translate_requires_nonblank_text(client, payload):
    assert client.post("/api/llm/translate", json=payload).status_code == 400


@pytest.mark.parametrize(
    "chat", [Mock(return_value=None), Mock(side_effect=RuntimeError)]
)
def test_translate_returns_error_without_a_translation(client, monkeypatch, chat):
    monkeypatch.setattr(translation_service.llm_gateway, "chat", chat)

    response = client.post("/api/llm/translate", json={"text": "猫が寝る。"})

    assert response.status_code == 500
    assert response.json() == {"error": "Translation unavailable"}
