from app.gateway.dictionary.dictionary_gateway import DictionaryGateway
from app.model.short_def import ShortDef


class FakeDictionaryGateway(DictionaryGateway):
    def __init__(self):
        self.short_entries: dict[str, ShortDef] = {}
        self.senses: dict[str, list[str]] = {}
        self.parts_of_speech: dict[str, list[str]] = {}
        self.priorities: dict[str, int] = {}

    def lookup_short(self, word: str) -> ShortDef | None:
        return self.short_entries.get(word)

    def lookup_senses(self, word: str) -> list[str] | None:
        return self.senses.get(word)

    def lookup_parts_of_speech(self, word: str) -> list[str]:
        return self.parts_of_speech.get(word, [])

    def lookup_priority(self, word: str) -> int:
        return self.priorities.get(word, 0)
