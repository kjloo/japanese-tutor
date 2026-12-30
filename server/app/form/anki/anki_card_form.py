from typing import ClassVar, override

from app.form.base_form import BaseForm
from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.model.anki.anki_values import AnkiValues


class AnkiCardForm(BaseForm):

    deck_id: int = None
    deck_name: str = ""
    model_name: str = ""
    settings: ClassVar[dict[str, str]] = {}

    def __init__(self, deck_id: int, json_data: dict[str]):
        self.deck_id = deck_id
        self.deck_name = json_data.get("deck_name", "")
        self.model_id = json_data.get("model_id")
        self.model_name = json_data.get("model_name", "")
        self.settings = json_data.get("settings", "")
        self.values = json_data.get("values")
        self.audio_filename = json_data.get("audio_filename")
        self.word_audio_filename = json_data.get("word_audio_filename")
        self.audio_field = json_data.get("audio_field", "sentence_audio")
        super().__init__()

    def to_req(self) -> AnkiCardRequest:
        values = None
        if self.values is not None:
            values = AnkiValues(
                **{
                    key: value
                    for key in AnkiValues.attributes()
                    if (value := self.values.get(key)) is not None
                }
            )
        return AnkiCardRequest(
            self.deck_id,
            self.deck_name,
            self.model_name,
            self.settings,
            values=values,
            audio_filename=self.audio_filename,
            word_audio_filename=self.word_audio_filename,
            model_id=self.model_id,
        )

    @override
    def _validate(self):
        if not self.deck_id:
            raise ValueError("Deck ID cannot be empty")
        if not self.deck_name:
            raise ValueError("Deck name cannot be empty")
        if type(self.model_id) is not int or self.model_id <= 0:
            raise ValueError("Model ID must be a positive integer")
        if not self.model_name:
            raise ValueError("Model name cannot be empty")
        if (
            not isinstance(self.settings, dict)
            or not self.settings
            or any(not isinstance(value, str) for value in self.settings.values())
        ):
            raise ValueError("Settings must contain at least one field mapping")
        if self.values is not None and (
            not isinstance(self.values, dict)
            or any(
                not isinstance(value, str)
                for key, value in self.values.items()
                if key in AnkiValues.attributes()
            )
        ):
            raise ValueError("Anki values must be an object with text values")
        for filename in (self.audio_filename, self.word_audio_filename):
            if filename is not None and (
                not isinstance(filename, str)
                or not filename.lower().endswith(".mp3")
                or any(token in filename for token in ("/", "\\", "..", "\0"))
            ):
                raise ValueError("Audio filename must be a generated MP3 basename")
        if self.audio_field != "sentence_audio":
            raise ValueError("Use word_audio_filename for word audio")
        if self.audio_filename and self.audio_filename == self.word_audio_filename:
            raise ValueError(
                "Word audio and sentence audio must be distinct recordings"
            )
