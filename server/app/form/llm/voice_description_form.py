from typing import override

from app.form.base_form import BaseForm


class VoiceDescriptionForm(BaseForm):
    text: str
    language: str | None

    def __init__(self, payload: dict):
        self._payload = payload
        super().__init__()

    @override
    def _validate(self):
        text = self._payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Text to speak is required")

        language = self._payload.get("language")
        if "language" in self._payload and (
            not isinstance(language, str) or not language.strip()
        ):
            raise ValueError("Language must be a non-empty string")

        self.text = text.strip()
        self.language = language.strip() if isinstance(language, str) else None
