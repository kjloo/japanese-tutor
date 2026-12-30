from unittest.mock import Mock

import pytest
from bson import ObjectId
from pymongo.errors import ConnectionFailure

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
