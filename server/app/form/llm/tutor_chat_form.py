from enum import StrEnum
from typing import override

from app.form.base_form import BaseForm
from app.model.llm.tutor_chat import (
    ChatRole,
    JLPTLevel,
    TutorMessage,
    TutorMode,
    TutorRegister,
)


class TutorChatForm(BaseForm):
    messages: list[TutorMessage]
    jlpt_level: JLPTLevel
    register: TutorRegister
    mode: TutorMode
    target_item: str | None
    partner_name: str | None
    known_words: list[str] | None
    max_tokens: int

    def __init__(self, payload: dict):
        self._payload = payload
        super().__init__()

    @override
    def _validate(self):
        payload = self._payload
        self.messages = self._validate_messages(payload.get("messages"))
        self.jlpt_level = self._enum_value("jlpt_level", JLPTLevel.N5)
        self.register = self._enum_value("register", TutorRegister.CASUAL)
        self.mode = self._enum_value("mode", TutorMode.EVERYDAY)

        target_item = payload.get("target_item")
        if target_item is not None and not isinstance(target_item, str):
            raise ValueError("target_item must be a string or null")
        self.target_item = (target_item or "").strip() or None

        partner_name = payload.get("partner_name")
        if partner_name is not None and not isinstance(partner_name, str):
            raise ValueError("partner_name must be a string or null")
        self.partner_name = (partner_name or "").strip() or None
        if self.partner_name and len(self.partner_name) > 100:
            raise ValueError("partner_name must have at most 100 characters")

        self.known_words = None
        if "known_words" in payload:
            words = payload["known_words"]
            if not isinstance(words, list) or not all(
                isinstance(word, str) for word in words
            ):
                raise ValueError("known_words must be a list of strings")
            self.known_words = list(
                dict.fromkeys(word.strip() for word in words if word.strip())
            )

        self.max_tokens = payload.get("max_tokens", 1000)
        if type(self.max_tokens) is not int or self.max_tokens <= 0:
            raise ValueError("max_tokens must be a positive integer")

    def _enum_value[T: StrEnum](self, field: str, default: T) -> T:
        enum_type = type(default)
        try:
            return enum_type(self._payload.get(field, default))
        except ValueError as exc:
            choices = ", ".join(enum_type)
            raise ValueError(f"{field} must be one of: {choices}") from exc

    @staticmethod
    def _validate_messages(value: object) -> list[TutorMessage]:
        if not isinstance(value, list) or not value:
            raise ValueError("messages must be a non-empty list")

        messages: list[TutorMessage] = []
        for message in value:
            if not isinstance(message, dict):
                raise ValueError("messages must contain objects")  # noqa: TRY004
            role = message.get("role")
            content = message.get("content")
            if role not in (ChatRole.USER, ChatRole.ASSISTANT):
                raise ValueError("messages must have a user or assistant role")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("messages must have non-empty string content")
            messages.append({"role": role, "content": content})

        if messages[-1]["role"] != ChatRole.USER:
            raise ValueError("messages must end with a user message")
        return messages
