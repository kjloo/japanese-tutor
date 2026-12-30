from pydantic import BaseModel, Field

from app.model.anki.anki_source import AnkiSource

__all__ = ["AnkiSettings", "AnkiSource"]


class AnkiSettings(BaseModel):
    id: str | None = None
    name: str
    deck_id: int
    deck_name: str
    model_id: int
    model_name: str
    source: AnkiSource = AnkiSource.MINING
    settings: dict[str, object] = Field(default_factory=dict)
    is_default: bool = False

    def to_dict(self) -> dict:
        return {"_id": self.id, **self.model_dump(mode="json", exclude={"id"})}
