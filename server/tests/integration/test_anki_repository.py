import pytest
from bson import ObjectId
from mongoengine import NotUniqueError
from pymongo.errors import ConnectionFailure

from app.model.anki.anki_default_document import AnkiDefaultDocument
from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.model.anki.anki_settings_document import AnkiSettingsDocument
from app.module.repository_module import anki_repository
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from app.repository.anki.mongo_anki_repository import MongoAnkiRepository


@pytest.fixture(autouse=True)
def clean_anki_collections(mongo_test):
    yield
    AnkiSettingsDocument.drop_collection()
    AnkiDefaultDocument.drop_collection()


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
    chat = save("Chat", AnkiSource.CHAT, is_default=True)
    other = save("Other", AnkiSource.TTS)
    assert anki_repository.get_config(first.id).is_default
    assert not anki_repository.get_config(other.id).is_default
    second = save("Second", AnkiSource.TTS, is_default=True)
    assert not anki_repository.get_config(first.id).is_default
    assert anki_repository.get_config(second.id).is_default
    assert anki_repository.get_config(mining.id).is_default
    assert anki_repository.get_config(chat.id).is_default

    AnkiSettingsDocument.objects(id=second.id).update_one(set__is_default=True)
    with pytest.raises(NotUniqueError):
        AnkiSettingsDocument.objects(id=first.id).update_one(set__is_default=True)
    with pytest.raises(AnkiConfigConflictError):
        save("Mining", AnkiSource.TTS, is_default=True)
    assert anki_repository.get_config(second.id).is_default

    second.is_default = False
    saved = anki_repository.upsert_config(second)
    assert saved.id == second.id
    assert not anki_repository.get_config(second.id).is_default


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
    assert legacy.is_default
    assert AnkiDefaultDocument.objects.get(source="mining").config_id == identifier
    assert legacy in anki_repository.get_all_configs(AnkiSource.MINING)
    assert legacy not in anki_repository.get_all_configs(AnkiSource.TTS)
    assert anki_repository.get_config("invalid") is None
    assert anki_repository.get_config(str(ObjectId())) is None

    replacement = anki_repository.upsert_config(
        legacy.model_copy(update={"id": None, "name": "Replacement"})
    )
    assert replacement.is_default
    assert not anki_repository.get_config(legacy.id).is_default
    anki_repository.upsert_config(replacement.model_copy(update={"is_default": False}))
    assert not any(
        preset.is_default
        for preset in MongoAnkiRepository().get_all_configs(AnkiSource.MINING)
    )


def test_new_repository_reads_the_saved_custom_mapping():
    config = AnkiSettings(
        name="Custom mapping",
        deck_id=17,
        deck_name="Japanese",
        model_id=24,
        model_name="My note type",
        source=AnkiSource.CHAT,
        settings={"What I heard": "sentence", "What it means": "translation"},
        is_default=True,
    )
    saved = MongoAnkiRepository().upsert_config(config)

    reloaded = MongoAnkiRepository()
    assert reloaded.get_config(saved.id) == saved
    assert reloaded.get_all_configs(AnkiSource.CHAT) == [saved]


def test_interrupted_switch_keeps_old_default(monkeypatch):
    repository = MongoAnkiRepository()
    old = repository.upsert_config(
        AnkiSettings(
            name="Before interruption",
            deck_id=1,
            deck_name="Japanese",
            model_id=2,
            model_name="Custom",
            source=AnkiSource.TTS,
            is_default=True,
        )
    )
    collection = AnkiDefaultDocument._get_collection()

    def fail_update(*args, **kwargs):
        raise ConnectionFailure("interrupted switch")

    with monkeypatch.context() as patch:
        patch.setattr(collection, "update_one", fail_update)
        with pytest.raises(ConnectionFailure, match="interrupted switch"):
            repository.upsert_config(
                old.model_copy(update={"id": None, "name": "Interrupted preset"})
            )

    configs = {config.name: config for config in repository.get_all_configs()}
    assert configs[old.name].is_default
    assert not configs["Interrupted preset"].is_default


def test_moved_preset_and_dangling_pointer_are_not_reported_as_defaults():
    repository = MongoAnkiRepository()
    preset = repository.upsert_config(
        AnkiSettings(
            name="Move me",
            deck_id=1,
            deck_name="Japanese",
            model_id=2,
            model_name="Custom",
            source=AnkiSource.MINING,
            is_default=True,
        )
    )
    moved = repository.upsert_config(
        preset.model_copy(update={"source": AnkiSource.TTS})
    )
    assert moved.is_default
    assert repository.get_all_configs(AnkiSource.MINING) == []
    assert AnkiDefaultDocument.objects.get(source="mining").config_id is None

    collection = AnkiDefaultDocument._get_collection()
    collection.update_one({"_id": "tts"}, {"$set": {"config_id": ObjectId()}})
    collection.update_one(
        {"_id": "mining"}, {"$set": {"config_id": ObjectId(moved.id)}}
    )
    assert not repository.get_config(moved.id).is_default
    assert not any(config.is_default for config in repository.get_all_configs())
