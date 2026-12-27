from dataclasses import dataclass


@dataclass(frozen=True)
class AnkiNote:
    note_id: int
    model_name: str
    fields: dict[str, str]
    card_ids: list[int]
