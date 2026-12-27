from typing import override

from app.form.base_form import BaseForm

DEFAULT_SEED_TEXT = "こんにちは。きょうもいい天気ですね。あとで一緒に散歩しませんか。"


class SessionVoiceForm(BaseForm):
    def __init__(self, payload: dict):
        self.instruct = self._text(payload.get("instruct"), "instruct", 1000)
        self.lang = self._text(payload.get("lang", "Japanese"), "lang", 50)
        self.seed_text = self._text(
            payload.get("seed_text", DEFAULT_SEED_TEXT), "seed_text", 300
        )
        super().__init__()

    @staticmethod
    def _text(value: object, field: str, limit: int) -> str:
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
            raise ValueError(f"{field} must contain 1 to {limit} characters.")
        return value.strip()

    @override
    def _validate(self):
        if self.lang.casefold() != "japanese" and self.seed_text == DEFAULT_SEED_TEXT:
            raise ValueError("Supply seed_text when lang is not Japanese.")
