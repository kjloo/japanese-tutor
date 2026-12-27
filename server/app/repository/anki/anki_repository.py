from bson import ObjectId
from mongoengine import Q

from app.model.anki.anki_settings import AnkiSettings, AnkiSource


class AnkiRepository:
    def upsert_config(self, config: AnkiSettings):
        """
        Inserts a new AnkiSettings document or updates an existing one based on the presence of _id.
        If _id is present, it updates the existing document; otherwise, it creates a new one.
        """
        if not config.is_default:
            config.save()
            return

        config.is_default = False
        config.save()
        AnkiSettings.objects(
            self._source_query(AnkiSource(config.source)),
            id__ne=config.id,
            is_default=True,
        ).update(set__is_default=False)
        config.update(set__is_default=True)
        config.reload()

    def get_config(self, config_id: str) -> AnkiSettings | None:
        try:
            return AnkiSettings.objects(id=ObjectId(config_id)).first()
        except Exception:  # noqa: BLE001
            return None

    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        if source is None:
            return list(AnkiSettings.objects.all())
        return list(AnkiSettings.objects(self._source_query(source)))

    @staticmethod
    def _source_query(source: AnkiSource) -> Q:
        query = Q(source=source.value)
        if source == AnkiSource.MINING:
            query |= Q(source__exists=False)
        return query


anki_repository = AnkiRepository()
