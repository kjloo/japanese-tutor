from unittest.mock import Mock

from app.module import repository_module
from app.service import word_service
from tests.fakes.fake_word_repository import FakeWordRepository


def test_sync_returns_merged_words_from_one_write(client, monkeypatch):
    repository = FakeWordRepository(["鳥"])
    add_words = Mock(wraps=repository.add_words)
    monkeypatch.setattr(repository, "add_words", add_words)
    monkeypatch.setattr(repository_module, "word_repository", repository)
    monkeypatch.setattr(word_service, "ignore_list", {"猫"})
    monkeypatch.setattr(
        word_service.anki_service, "get_cards_in_deck", Mock(return_value=["犬"])
    )

    response = client.post(
        "/api/word/ignore-list/sync",
        json={"deck_id": 123, "field_name": "Expression"},
    )

    assert response.status_code == 200
    assert set(response.json()["ignore_list"]) == {"猫", "犬", "鳥"}
    add_words.assert_called_once()
