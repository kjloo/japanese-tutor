from typing import override

from app.form.base_form import BaseForm


class AnkiPrepareForm(BaseForm):
    sentence: str
    word: str | None
    include_translation: bool
    include_word_audio: bool
    word_audio_voice: dict | None

    def __init__(self, payload: dict):
        self._payload = payload
        super().__init__()

    @override
    def _validate(self):
        sentence = self._payload.get("sentence", "")
        if not isinstance(sentence, str):
            raise TypeError("Sentence must be text")
        word = self._payload.get("word")
        if word is not None and (not isinstance(word, str) or not word.strip()):
            raise ValueError("Word must be non-blank text")
        if not sentence.strip() and word is None:
            raise ValueError("Provide a sentence or word")
        include_translation = self._payload.get("include_translation", False)
        if not isinstance(include_translation, bool):
            raise TypeError("include_translation must be a boolean")
        self.sentence = sentence.strip()
        self.word = word.strip() if word is not None else None
        self.include_translation = include_translation
        self.include_word_audio = self._payload.get("include_word_audio", False)
        if not isinstance(self.include_word_audio, bool):
            raise TypeError("include_word_audio must be a boolean")
        self.word_audio_voice = self._payload.get("word_audio_voice")
        if self.word_audio_voice is not None and not isinstance(
            self.word_audio_voice, dict
        ):
            raise TypeError("word_audio_voice must be an object")
