from bson import ObjectId
from bson.errors import InvalidId
from mongoengine import NotUniqueError, Q

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.model.anki.anki_settings_document import AnkiSettingsDocument
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from app.repository.anki.anki_repository import AnkiRepository


class MongoAnkiRepository(AnkiRepository):
    @staticmethod
    def _to_settings(document: AnkiSettingsDocument) -> AnkiSettings:
        return AnkiSettings(
            id=str(document.id),
            name=document.name,
            deck_id=document.deck_id,
            deck_name=document.deck_name,
            model_id=document.model_id,
            model_name=document.model_name,
            source=document.source,
            settings=dict(document.settings),
            is_default=document.is_default,
        )

    def upsert_config(self, config: AnkiSettings) -> AnkiSettings:
        values = config.model_dump(exclude={"id"}, mode="json")
        if config.id is not None:
            values["id"] = config.id
        document = AnkiSettingsDocument(**values)
        try:
            if config.is_default:
                document.is_default = False
                document.save()
                AnkiSettingsDocument.objects(
                    self._source_query(config.source),
                    id__ne=document.id,
                    is_default=True,
                ).update(set__is_default=False)
                document.update(set__is_default=True)
                document.reload()
            else:
                document.save()
        except NotUniqueError as exc:
            raise AnkiConfigConflictError(
                "An Anki configuration with this name or source default already exists."
            ) from exc
        return self._to_settings(document)

    def get_config(self, config_id: str) -> AnkiSettings | None:
        if not isinstance(config_id, str):
            return None
        try:
            identifier = ObjectId(config_id)
        except (InvalidId, TypeError, ValueError):
            return None
        document = AnkiSettingsDocument.objects(id=identifier).first()
        return self._to_settings(document) if document is not None else None

    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        documents = (
            AnkiSettingsDocument.objects.all()
            if source is None
            else AnkiSettingsDocument.objects(self._source_query(source))
        )
        return [self._to_settings(document) for document in documents]

    @staticmethod
    def _source_query(source: AnkiSource) -> Q:
        query = Q(source=source.value)
        if source == AnkiSource.MINING:
            query |= Q(source__exists=False)
        return query
