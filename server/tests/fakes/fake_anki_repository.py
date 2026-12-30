from uuid import uuid4

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from app.repository.anki.anki_repository import AnkiRepository


class FakeAnkiRepository(AnkiRepository):
    def __init__(self):
        self._configs: dict[str, AnkiSettings] = {}

    def upsert_config(self, config: AnkiSettings) -> AnkiSettings:
        identifier = config.id if config.id is not None else uuid4().hex[:24]
        if any(
            current.id != identifier and current.name == config.name
            for current in self._configs.values()
        ):
            raise AnkiConfigConflictError(
                "An Anki configuration with this name or source default already exists."
            )
        if config.is_default:
            for current in self._configs.values():
                if current.source == config.source:
                    current.is_default = False
        stored = config.model_copy(deep=True, update={"id": identifier})
        self._configs[identifier] = stored
        return stored.model_copy(deep=True)

    def get_config(self, config_id: str) -> AnkiSettings | None:
        config = self._configs.get(config_id)
        return config.model_copy(deep=True) if config is not None else None

    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        return [
            config.model_copy(deep=True)
            for config in self._configs.values()
            if source is None or config.source == source
        ]
