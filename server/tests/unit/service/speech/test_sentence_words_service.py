import pytest

from app.service.speech.sentence_words_service import extract_words


def test_extract_words_normalizes_and_deduplicates_content_words():
    assert extract_words("ﾊﾟﾝを食べた。パンを食べる。") == ["パン", "食べる"]


@pytest.mark.parametrize("text", ["", " \t　", "。"])
def test_extract_words_returns_no_words_without_content(text):
    assert extract_words(text) == []
