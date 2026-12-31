from app.repository.word.word_repository import WordRepository


class FakeWordRepository(WordRepository):
    def __init__(self, words: list[str] | None = None):
        self._words = set(words) if words is not None else None

    def add_words(self, words: list[str]) -> list[str]:
        if self._words is None:
            self._words = set()
        self._words.update(words)
        return self.get_words()

    def get_words(self) -> list[str]:
        return self.get_words_if_initialized() or []

    def get_words_if_initialized(self) -> list[str] | None:
        return list(self._words) if self._words is not None else None

    def remove_word(self, word: str) -> list[str]:
        if self._words is not None:
            self._words.discard(word)
        return self.get_words()
