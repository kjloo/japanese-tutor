from uuid import uuid4

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from app.repository.anki.anki_repository import AnkiRepository


class FakeAnkiRepository(AnkiRepository):
    def __init__(self):
        self._configs: dict[str, AnkiSettings] = {}
        self._defaults: dict[AnkiSource, str] = {}

    def _with_default(self, config: AnkiSettings) -> AnkiSettings:
        return config.model_copy(
            deep=True,
            update={"is_default": self._defaults.get(config.source) == config.id},
        )

    def upsert_config(self, config: AnkiSettings) -> AnkiSettings:
        identifier = config.id if config.id is not None else uuid4().hex[:24]
        if any(
            current.id != identifier and current.name == config.name
            for current in self._configs.values()
        ):
            raise AnkiConfigConflictError(
                "An Anki configuration with this name or source default already exists."
            )
        stored = config.model_copy(
            deep=True, update={"id": identifier, "is_default": False}
        )
        self._configs[identifier] = stored
        for source, default_id in list(self._defaults.items()):
            if default_id == identifier:
                del self._defaults[source]
        if config.is_default:
            self._defaults[config.source] = identifier
        return self._with_default(stored)

    def get_config(self, config_id: str) -> AnkiSettings | None:
        config = self._configs.get(config_id)
        return self._with_default(config) if config is not None else None

    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        return [
            self._with_default(config)
            for config in self._configs.values()
            if source is None or config.source == source
        ]
