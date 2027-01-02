from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.model.anki.anki_values import AnkiValues
from app.module import repository_module
from app.repository.anki.anki_repository import AnkiRepository


class AnkiSettingsService:
    def __init__(self, anki_repository: AnkiRepository | None = None):
        self.anki_repository = (
            repository_module.anki_repository
            if anki_repository is None
            else anki_repository
        )

    @staticmethod
    def get_anki_config_fields(source: AnkiSource | None = None) -> list[str]:
        fields = AnkiValues.attributes()
        if source == AnkiSource.CHAT:
            return [field for field in fields if field != "audio"]
        if source is not None:
            return [field for field in fields if field != "explanation"]
        return fields

    def save_anki_config(self, data: AnkiSettings) -> AnkiSettings:
        mapping = data.settings
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError("Settings must be a non-empty dictionary.")
        source = data.source
        source_fields = set(self.get_anki_config_fields(source))
        for field, value in mapping.items():
            if (
                not isinstance(field, str)
                or not field.strip()
                or not isinstance(value, str)
                or not value.strip()
            ):
                raise ValueError(
                    "Mapped field names and values must be non-empty strings."
                )
            if value not in source_fields:
                raise ValueError(f"Invalid mapped source field {value!r} for {source}.")
        return self.anki_repository.upsert_config(data)

    def get_anki_config(self, config_id: str) -> AnkiSettings | None:
        return self.anki_repository.get_config(config_id)

    def get_anki_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        return self.anki_repository.get_all_configs(source)


_default_service = AnkiSettingsService()


def get_anki_config_fields(source: AnkiSource | None = None) -> list[str]:
    return _default_service.get_anki_config_fields(source)


def save_anki_config(data: AnkiSettings) -> AnkiSettings:
    return _default_service.save_anki_config(data)


def get_anki_config(config_id: str) -> AnkiSettings | None:
    return _default_service.get_anki_config(config_id)


def get_anki_configs(source: AnkiSource | None = None) -> list[AnkiSettings]:
    return _default_service.get_anki_configs(source)
