import pytest
from bson import ObjectId
from mongoengine import NotUniqueError

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.model.anki.anki_settings_document import AnkiSettingsDocument
from app.module.repository_module import anki_repository
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError


@pytest.mark.usefixtures("mongo_test")
def test_default_config_is_replaced_only_within_its_source():
    def save(name, source, *, is_default=False):
        config = AnkiSettings(
            name=name,
            deck_id=1,
            deck_name="Japanese",
            model_id=2,
            model_name="Custom",
            source=source,
            settings={"Expression": "kanji"},
            is_default=is_default,
        )
        return anki_repository.upsert_config(config)

    first = save("First", AnkiSource.TTS, is_default=True)
    mining = save("Mining", AnkiSource.MINING, is_default=True)
    other = save("Other", AnkiSource.TTS)
    assert anki_repository.get_config(first.id).is_default
    assert not anki_repository.get_config(other.id).is_default
    second = save("Second", AnkiSource.TTS, is_default=True)
    assert not anki_repository.get_config(first.id).is_default
    assert anki_repository.get_config(second.id).is_default
    assert anki_repository.get_config(mining.id).is_default

    with pytest.raises(NotUniqueError):
        AnkiSettingsDocument.objects(id=first.id).update_one(set__is_default=True)
    with pytest.raises(AnkiConfigConflictError):
        save("Mining", AnkiSource.TTS, is_default=True)
    assert anki_repository.get_config(second.id).is_default

    second.is_default = False
    saved = anki_repository.upsert_config(second)
    assert saved.id == second.id
    assert not anki_repository.get_config(second.id).is_default


@pytest.mark.usefixtures("mongo_test")
def test_legacy_config_is_read_and_replaced_as_mining():
    collection = AnkiSettingsDocument._get_collection()
    data = {
        "name": "Legacy",
        "deck_id": 1,
        "deck_name": "Japanese",
        "model_id": 2,
        "model_name": "Custom",
        "settings": {"Expression": "kanji"},
        "is_default": True,
    }
    identifier = collection.insert_one(data).inserted_id
    legacy = anki_repository.get_config(str(identifier))
    assert legacy.source == AnkiSource.MINING
    assert legacy in anki_repository.get_all_configs(AnkiSource.MINING)
    assert legacy not in anki_repository.get_all_configs(AnkiSource.TTS)
    assert anki_repository.get_config("invalid") is None
    assert anki_repository.get_config(str(ObjectId())) is None

    replacement = anki_repository.upsert_config(
        legacy.model_copy(update={"id": None, "name": "Replacement"})
    )
    assert replacement.is_default
    assert not anki_repository.get_config(legacy.id).is_default
