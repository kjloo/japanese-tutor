from typing import override

from app.form.base_form import BaseForm


class TranslationForm(BaseForm):
    text: str

    def __init__(self, payload: dict):
        self._payload = payload
        super().__init__()

    @override
    def _validate(self):
        text = self._payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Text must be a non-blank string")
        self.text = text.strip()
