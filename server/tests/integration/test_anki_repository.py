import pytest
from mongoengine import NotUniqueError

from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.repository.anki.anki_repository import anki_repository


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
        anki_repository.upsert_config(config)
        return config

    first = save("First", AnkiSource.TTS, is_default=True)
    mining = save("Mining", AnkiSource.MINING, is_default=True)
    other = save("Other", AnkiSource.TTS)
    assert first.reload().is_default
    assert not other.reload().is_default
    second = save("Second", AnkiSource.TTS, is_default=True)
    assert not first.reload().is_default
    assert second.reload().is_default
    assert mining.reload().is_default

    with pytest.raises(NotUniqueError):
        first.update(set__is_default=True)
    with pytest.raises(NotUniqueError):
        save("Mining", AnkiSource.TTS, is_default=True)
    assert second.reload().is_default

    second.is_default = False
    anki_repository.upsert_config(second)
    assert not second.reload().is_default
