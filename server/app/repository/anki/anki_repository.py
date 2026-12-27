from bson import ObjectId
from mongoengine import Q

from app.model.anki.anki_settings import AnkiSettings, AnkiSource


class AnkiRepository:
    def upsert_config(self, config: AnkiSettings):
        """
        Inserts a new AnkiSettings document or updates an existing one based on the presence of _id.
        If _id is present, it updates the existing document; otherwise, it creates a new one.
        """
        config.save()

    def get_config(self, config_id: str) -> AnkiSettings | None:
        try:
            return AnkiSettings.objects(id=ObjectId(config_id)).first()
        except Exception:  # noqa: BLE001
            return None

    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        if source is None:
            return list(AnkiSettings.objects.all())
        query = Q(source=source.value)
        if source == AnkiSource.MINING:
            query |= Q(source__exists=False)
        return list(AnkiSettings.objects(query))


anki_repository = AnkiRepository()
