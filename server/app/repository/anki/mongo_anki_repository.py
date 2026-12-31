from bson import ObjectId
from bson.errors import InvalidId
from mongoengine import NotUniqueError, Q

from app.model.anki.anki_default_document import AnkiDefaultDocument
from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.model.anki.anki_settings_document import AnkiSettingsDocument
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from app.repository.anki.anki_repository import AnkiRepository


class MongoAnkiRepository(AnkiRepository):
    @staticmethod
    def _to_settings(
        document: AnkiSettingsDocument, default_id: ObjectId | None
    ) -> AnkiSettings:
        return AnkiSettings(
            id=str(document.id),
            name=document.name,
            deck_id=document.deck_id,
            deck_name=document.deck_name,
            model_id=document.model_id,
            model_name=document.model_name,
            source=document.source,
            settings=dict(document.settings),
            is_default=document.id == default_id,
        )

    def _get_default_id(self, source: AnkiSource) -> ObjectId | None:
        collection = AnkiDefaultDocument._get_collection()
        key = {"_id": source.value}
        projection = {"config_id": 1}
        pointer = collection.find_one(key, projection)
        if pointer is None:
            legacy = AnkiSettingsDocument.objects(
                self._source_query(source), is_default=True
            ).first()
            if legacy is None:
                return None
            collection.update_one(
                key, {"$setOnInsert": {"config_id": legacy.id}}, upsert=True
            )
            pointer = collection.find_one(key, projection)
        return pointer["config_id"] if pointer is not None else None

    def upsert_config(self, config: AnkiSettings) -> AnkiSettings:
        self._get_default_id(config.source)
        values = config.model_dump(exclude={"id", "is_default"}, mode="json")
        if config.id is not None:
            values["id"] = config.id
        document = AnkiSettingsDocument(**values, is_default=False)
        try:
            document.save()
        except NotUniqueError as exc:
            raise AnkiConfigConflictError(
                "An Anki configuration with this name or source default already exists."
            ) from exc
        collection = AnkiDefaultDocument._get_collection()
        stale = {"config_id": document.id}
        if config.is_default:
            collection.update_one(
                {"_id": config.source.value},
                {"$set": {"config_id": document.id}},
                upsert=True,
            )
            stale["_id"] = {"$ne": config.source.value}
        # Keep an explicit empty pointer so a cleared legacy default cannot reseed.
        collection.update_many(stale, {"$set": {"config_id": None}})
        return self._to_settings(document, self._get_default_id(config.source))

    def get_config(self, config_id: str) -> AnkiSettings | None:
        if not isinstance(config_id, str):
            return None
        try:
            identifier = ObjectId(config_id)
        except (InvalidId, TypeError, ValueError):
            return None
        document = AnkiSettingsDocument.objects(id=identifier).first()
        if document is None:
            return None
        return self._to_settings(
            document, self._get_default_id(AnkiSource(document.source))
        )

    def get_all_configs(self, source: AnkiSource | None = None) -> list[AnkiSettings]:
        documents = (
            AnkiSettingsDocument.objects.all()
            if source is None
            else AnkiSettingsDocument.objects(self._source_query(source))
        )
        defaults: dict[AnkiSource, ObjectId | None] = {}
        configs = []
        for document in documents:
            document_source = AnkiSource(document.source)
            if document_source not in defaults:
                defaults[document_source] = self._get_default_id(document_source)
            configs.append(self._to_settings(document, defaults[document_source]))
        return configs

    @staticmethod
    def _source_query(source: AnkiSource) -> Q:
        query = Q(source=source.value)
        if source == AnkiSource.MINING:
            query |= Q(source__exists=False)
        return query
