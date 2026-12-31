from unittest.mock import Mock, call

import pytest
from bson import ObjectId
from pymongo.errors import ConnectionFailure

from app.model.anki.anki_default_document import AnkiDefaultDocument
from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.model.anki.anki_settings_document import AnkiSettingsDocument
from app.repository.anki.mongo_anki_repository import MongoAnkiRepository


def test_invalid_config_id_does_not_query_mongo(monkeypatch):
    query = Mock()
    monkeypatch.setattr(AnkiSettingsDocument, "_get_collection", query)
    assert MongoAnkiRepository().get_config("invalid") is None
    query.assert_not_called()


def test_mongo_lookup_failure_is_not_reported_as_missing(monkeypatch):
    identifier = ObjectId()
    query = Mock(side_effect=ConnectionFailure("database unavailable"))
    monkeypatch.setattr(AnkiSettingsDocument, "_get_collection", query)
    with pytest.raises(ConnectionFailure, match="database unavailable"):
        MongoAnkiRepository().get_config(str(identifier))
    query.assert_called_once_with()


def test_failed_default_update_leaves_previous_pointer_intact(monkeypatch):
    previous_id, new_id = ObjectId(), ObjectId()
    old = AnkiSettingsDocument(
        id=previous_id,
        name="Previous",
        deck_id=1,
        deck_name="Japanese",
        model_id=2,
        model_name="Custom",
        source=AnkiSource.TTS.value,
    )
    documents = Mock()
    documents.return_value.first.return_value = old
    monkeypatch.setattr(AnkiSettingsDocument, "_get_collection", Mock())
    monkeypatch.setattr(AnkiSettingsDocument, "objects", documents)
    calls = Mock()
    calls.save.return_value = None
    monkeypatch.setattr(AnkiSettingsDocument, "save", calls.save)
    calls.defaults.find_one.return_value = {"config_id": previous_id}
    calls.defaults.update_one.side_effect = ConnectionFailure("default switch failed")
    monkeypatch.setattr(AnkiDefaultDocument, "_get_collection", lambda: calls.defaults)
    config = AnkiSettings(
        id=str(new_id),
        name="New",
        deck_id=1,
        deck_name="Japanese",
        model_id=2,
        model_name="Custom",
        source=AnkiSource.TTS,
        is_default=True,
    )
    repository = MongoAnkiRepository()

    with pytest.raises(ConnectionFailure, match="default switch failed"):
        repository.upsert_config(config)

    assert calls.mock_calls[:3] == [
        call.defaults.find_one({"_id": "tts"}, {"config_id": 1}),
        call.save(),
        call.defaults.update_one(
            {"_id": "tts"}, {"$set": {"config_id": new_id}}, upsert=True
        ),
    ]
    assert repository.get_config(str(previous_id)).is_default


@pytest.mark.parametrize("pointer", [None, ObjectId()])
def test_empty_or_dangling_pointer_ignores_legacy_flag(monkeypatch, pointer):
    document = AnkiSettingsDocument(
        id=ObjectId(),
        name="Legacy",
        deck_id=1,
        deck_name="Japanese",
        model_id=2,
        model_name="Custom",
        is_default=True,
    )
    documents = Mock()
    documents.return_value.first.return_value = document
    documents.all.return_value = [document]
    monkeypatch.setattr(AnkiSettingsDocument, "_get_collection", Mock())
    monkeypatch.setattr(AnkiSettingsDocument, "objects", documents)
    defaults = Mock()
    defaults.find_one.return_value = {"config_id": pointer}
    monkeypatch.setattr(AnkiDefaultDocument, "_get_collection", lambda: defaults)
    repository = MongoAnkiRepository()

    assert not repository.get_config(str(document.id)).is_default
    assert not repository.get_all_configs()[0].is_default
    defaults.update_one.assert_not_called()
