from dataclasses import dataclass


@dataclass(frozen=True)
class AnkiNoteDraft:
    deck_name: str
    model_name: str
    fields: dict[str, str]
    tags: list[str]
