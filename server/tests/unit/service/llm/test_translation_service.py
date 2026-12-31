from unittest.mock import Mock

import pytest

from app.service.llm import translation_service


def test_translate_uses_a_separate_user_message(monkeypatch):
    chat = Mock(return_value=" The cat sleeps.\n")
    monkeypatch.setattr(translation_service.llm_gateway, "chat", chat)

    assert translation_service.translate("猫が寝る。") == "The cat sleeps."
    assert chat.call_args.args[0][-1] == {"role": "user", "content": "猫が寝る。"}


@pytest.mark.parametrize("reply", [None, "", " \n"])
def test_translate_rejects_empty_provider_replies(monkeypatch, reply):
    monkeypatch.setattr(
        translation_service.llm_gateway, "chat", Mock(return_value=reply)
    )

    with pytest.raises(ValueError, match="No translation"):
        translation_service.translate("猫が寝る。")
