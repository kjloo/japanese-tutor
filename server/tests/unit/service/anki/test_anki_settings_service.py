import pytest

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.service.anki.anki_settings_service import AnkiSettingsService
from tests.fakes.fake_anki_repository import FakeAnkiRepository


def test_service_saves_returns_and_filters_settings():
    service = AnkiSettingsService(FakeAnkiRepository())
    config = AnkiSettings(
        name="Speech",
        deck_id=1,
        deck_name="Japanese",
        model_id=2,
        model_name="Custom",
        settings={"Expression": "sentence"},
        source=AnkiSource.TTS,
    )

    assert config.to_dict()["_id"] is None
    assert service.get_anki_configs() == []
    saved = service.save_anki_config(config)
    assert saved.id is not None
    assert config.id is None
    assert saved.to_dict() == {
        "_id": saved.id,
        "name": "Speech",
        "deck_id": 1,
        "deck_name": "Japanese",
        "model_id": 2,
        "model_name": "Custom",
        "settings": {"Expression": "sentence"},
        "source": "tts",
        "is_default": False,
    }
    assert service.get_anki_config(saved.id) == saved
    assert service.get_anki_config("missing") is None
    assert service.get_anki_configs(AnkiSource.TTS) == [saved]
    assert service.get_anki_configs(AnkiSource.MINING) == []
    assert "audio" not in service.get_anki_config_fields(AnkiSource.CHAT)
    assert "sentence_audio" in service.get_anki_config_fields(AnkiSource.CHAT)
    assert "explanation" in service.get_anki_config_fields(AnkiSource.CHAT)
    assert "explanation" not in service.get_anki_config_fields(AnkiSource.MINING)
    assert "audio" in service.get_anki_config_fields()


def test_service_does_not_turn_repository_failures_into_missing_configs(monkeypatch):
    repository = FakeAnkiRepository()

    def unavailable(config_id):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(repository, "get_config", unavailable)
    with pytest.raises(RuntimeError, match="database unavailable"):
        AnkiSettingsService(repository).get_anki_config("config")
