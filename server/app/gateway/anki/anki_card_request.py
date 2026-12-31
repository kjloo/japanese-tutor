from dataclasses import dataclass, field

from app.model.anki.anki_values import AnkiValues


@dataclass
class AnkiCardRequest:
    deck_id: int
    deck_name: str
    model_name: str
    settings: dict[str, str]
    values: AnkiValues | None = None
    audio_filename: str | None = None
    word_audio_filename: str | None = None
    model_id: int = field(kw_only=True)
