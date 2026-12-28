"""Integration tests for the word repository against a real MongoDB (Docker)."""

import json

import pytest

from app.model.word.word_list import WordList


@pytest.fixture(autouse=True)
def clear_word_list():
    """
    Automatically clear the WordList collection before each test.
    """
    WordList.objects.delete()


@pytest.mark.usefixtures("mongo_test")
def test_add_words():
    from app.repository.word.word_repository import word_repository

    words = ["apple", "banana", "cherry"]
    word_list = word_repository.add_words(words)
    assert set(word_list.words) == set(words)

    more_words = ["banana", "date", "fig"]
    updated_word_list = word_repository.add_words(more_words)
    assert set(updated_word_list.words) == {
        "apple",
        "banana",
        "cherry",
        "date",
        "fig",
    }


@pytest.mark.usefixtures("mongo_test")
def test_get_words():
    from app.repository.word.word_repository import word_repository

    words = ["apple", "banana", "cherry"]
    word_list = word_repository.add_words(words)
    assert set(word_list.words) == set(words)
    current_words = word_repository.get_words()
    assert set(current_words) == set(words)


@pytest.mark.usefixtures("mongo_test")
def test_get_words_empty():
    from app.repository.word.word_repository import word_repository

    current_words = word_repository.get_words()
    assert current_words == []


@pytest.mark.usefixtures("mongo_test")
def test_remove_word():
    from app.repository.word.word_repository import word_repository

    words = ["apple", "banana", "cherry"]
    word_repository.add_words(words)

    current_words = word_repository.remove_word("banana")
    assert set(current_words.words) == {"apple", "cherry"}

    # Removing a non-existent word should not raise an error
    current_words = word_repository.remove_word("date")
    assert set(current_words.words) == {"apple", "cherry"}


@pytest.mark.usefixtures("mongo_test")
def test_load_ignore_list_seeds_empty_mongodb_from_file(monkeypatch, tmp_path):
    from app.module import dictionary_module
    from app.repository.word.word_repository import word_repository

    canonical = tmp_path / "server" / ".ignorelist.json"
    canonical.parent.mkdir(parents=True)
    canonical.write_text(json.dumps(["猫", "犬"]), encoding="utf-8")

    monkeypatch.setattr(dictionary_module, "ignore_list_file", str(canonical))
    monkeypatch.setattr(
        dictionary_module,
        "legacy_ignore_list_file",
        str(tmp_path / ".ignorelist.json"),
    )

    loaded = dictionary_module._load_ignore_list()

    assert loaded == {"猫", "犬"}
    assert set(word_repository.get_words()) == {"猫", "犬"}

    # Once MongoDB is populated, subsequent loads read from MongoDB rather than the file.
    canonical.write_text(json.dumps(["鳥"]), encoding="utf-8")
    assert dictionary_module._load_ignore_list() == {"猫", "犬"}

    # After the user deliberately clears MongoDB, restart must not re-import from disk.
    word_repository.remove_word("猫")
    word_repository.remove_word("犬")
    assert word_repository.get_words_if_initialized() == []
    assert dictionary_module._load_ignore_list() == set()
    assert word_repository.get_words() == []
