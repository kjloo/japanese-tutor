from tests.fakes.fake_word_repository import FakeWordRepository


def test_uninitialized_and_initialized_empty_are_distinct():
    repo = FakeWordRepository()
    assert repo.get_words_if_initialized() is None
    assert repo.get_words() == []
    assert repo.remove_word("猫") == []
    assert repo.get_words_if_initialized() is None
    assert repo.add_words([]) == []
    assert repo.get_words_if_initialized() == []


def test_add_and_remove_words_return_detached_snapshots():
    repo = FakeWordRepository(["猫"])
    snapshot = repo.add_words(["猫", "犬", "犬"])
    assert set(snapshot) == {"猫", "犬"}
    snapshot.clear()
    assert set(repo.remove_word("鳥")) == {"猫", "犬"}
    assert repo.remove_word("猫") == ["犬"]
    assert repo.remove_word("犬") == []
    assert repo.get_words_if_initialized() == []
