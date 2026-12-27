from typing import override

from app.form.base_form import BaseForm


class AnkiPrepareForm(BaseForm):
    sentence: str
    word: str | None
    include_translation: bool

    def __init__(self, payload: dict):
        self._payload = payload
        super().__init__()

    @override
    def _validate(self):
        sentence = self._payload.get("sentence")
        if not isinstance(sentence, str) or not sentence.strip():
            raise ValueError("Sentence is required")
        word = self._payload.get("word")
        if word is not None and (not isinstance(word, str) or not word.strip()):
            raise ValueError("Word must be non-blank text")
        include_translation = self._payload.get("include_translation", False)
        if not isinstance(include_translation, bool):
            raise TypeError("include_translation must be a boolean")
        self.sentence = sentence.strip()
        self.word = word.strip() if word is not None else None
        self.include_translation = include_translation
