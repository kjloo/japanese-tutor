from dataclasses import dataclass


@dataclass(frozen=True)
class AnkiNotePreflight:
    can_add: bool
    error: str | None = None
