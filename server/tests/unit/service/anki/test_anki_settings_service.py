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

    assert config.model_dump()["id"] is None
    assert service.get_anki_configs() == []
    saved = service.save_anki_config(data=config)
    assert saved.id is not None
    assert config.id is None
    assert saved.model_dump(mode="json") == {
        "id": saved.id,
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


@pytest.mark.parametrize(
    ("mapping", "message"),
    [
        ([], "non-empty dictionary"),
        ({}, "non-empty dictionary"),
        ({1: "sentence"}, "non-empty strings"),
        ({" ": "sentence"}, "non-empty strings"),
        ({"Expression": 7}, "non-empty strings"),
        ({"Expression": " "}, "non-empty strings"),
        ({"Expression": "explanation"}, "explanation.*tts"),
    ],
)
def test_rejects_invalid_mapping_before_saving(mapping, message):
    repository = FakeAnkiRepository()
    service = AnkiSettingsService(repository)
    config = AnkiSettings.model_construct(
        name="Speech",
        deck_id=1,
        deck_name="Japanese",
        model_id=2,
        model_name="Custom",
        settings=mapping,
        source=AnkiSource.TTS,
    )

    with pytest.raises(ValueError, match=message):
        service.save_anki_config(config)

    assert repository.get_all_configs() == []


def test_service_does_not_turn_repository_failures_into_missing_configs(monkeypatch):
    repository = FakeAnkiRepository()

    def unavailable(config_id):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(repository, "get_config", unavailable)
    with pytest.raises(RuntimeError, match="database unavailable"):
        AnkiSettingsService(repository).get_anki_config("config")
