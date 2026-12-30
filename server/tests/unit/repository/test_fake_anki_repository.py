import pytest

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from tests.fakes.fake_anki_repository import FakeAnkiRepository


def config(name, source=AnkiSource.MINING):
    return AnkiSettings(
        name=name,
        deck_id=1,
        deck_name="Japanese",
        model_id=2,
        model_name="Custom",
        settings={"Expression": "sentence"},
        source=source,
        is_default=True,
    )


def test_fake_upserts_defaults_per_source_without_sharing_mutable_settings():
    repo = FakeAnkiRepository()
    assert repo.get_all_configs() == []
    first = repo.upsert_config(config("First"))
    speech = repo.upsert_config(config("Speech", AnkiSource.TTS))
    second = repo.upsert_config(config("Second"))
    assert not repo.get_config(first.id).is_default
    assert repo.get_config(speech.id).is_default
    assert repo.get_all_configs(AnkiSource.MINING)[1] == second

    updated = repo.upsert_config(second.model_copy(update={"is_default": False}))
    assert updated.id == second.id
    assert not repo.get_config(second.id).is_default
    updated.settings.clear()
    assert repo.get_config(second.id).settings == {"Expression": "sentence"}


def test_fake_rejects_duplicate_names_without_changing_default():
    repo = FakeAnkiRepository()
    first = repo.upsert_config(config("First"))
    with pytest.raises(AnkiConfigConflictError):
        repo.upsert_config(config("First", AnkiSource.TTS))
    assert repo.get_all_configs() == [first]


def test_fake_moves_a_default_to_its_new_source():
    repo = FakeAnkiRepository()
    existing = repo.upsert_config(config("Speech", AnkiSource.TTS))
    mining = repo.upsert_config(config("Mining"))

    moved = repo.upsert_config(mining.model_copy(update={"source": AnkiSource.TTS}))
    assert moved.is_default
    assert repo.get_all_configs(AnkiSource.MINING) == []
    assert not repo.get_config(existing.id).is_default

    returned = repo.upsert_config(
        moved.model_copy(update={"source": AnkiSource.MINING, "is_default": False})
    )
    assert not returned.is_default
    assert not any(preset.is_default for preset in repo.get_all_configs())
