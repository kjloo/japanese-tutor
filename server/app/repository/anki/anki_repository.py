from abc import ABC, abstractmethod

from app.model.anki.anki_settings import AnkiSettings, AnkiSource


class AnkiRepository(ABC):
    @abstractmethod
    def upsert_config(self, config: AnkiSettings) -> AnkiSettings:
        """Save by ID or insert, enforcing unique names and per-source defaults."""

    @abstractmethod
    def get_config(self, config_id: str) -> AnkiSettings | None:
        pass

    @abstractmethod
    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        pass
