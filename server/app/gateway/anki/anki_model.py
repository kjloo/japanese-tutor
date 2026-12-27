from dataclasses import dataclass


@dataclass(frozen=True)
class AnkiModel:
    model_id: int
    name: str
