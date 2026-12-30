from app.model.word.word_list import WordList
from app.repository.word.word_repository import WordRepository


class MongoWordRepository(WordRepository):
    @staticmethod
    def _get_document() -> WordList | None:
        return WordList.objects.first()

    def add_words(self, words: list[str]) -> list[str]:
        document = self._get_document()
        if document is None:
            document = WordList(words=[])
        document.words = list(set(document.words) | set(words))
        document.save()
        return list(document.words)

    def get_words(self) -> list[str]:
        return self.get_words_if_initialized() or []

    def get_words_if_initialized(self) -> list[str] | None:
        document = self._get_document()
        return list(document.words) if document is not None else None

    def remove_word(self, word: str) -> list[str]:
        document = self._get_document()
        if document is None:
            return []
        if word in document.words:
            document.words.remove(word)
            document.save()
        return list(document.words)
