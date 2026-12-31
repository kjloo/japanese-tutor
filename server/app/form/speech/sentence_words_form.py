from typing import override

from app.form.base_form import BaseForm


class SentenceWordsForm(BaseForm):
    text: str

    def __init__(self, payload: dict):
        self._payload = payload
        super().__init__()

    @override
    def _validate(self):
        text = self._payload.get("text")
        if not isinstance(text, str):
            raise TypeError("Text must be a string")
        self.text = text
