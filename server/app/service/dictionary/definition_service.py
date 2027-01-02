from unicodedata import normalize

from app.gateway.dictionary.dictionary_gateway import DictionaryGateway
from app.model.short_def import ShortDef, format_values
from app.module import gateway_module


def _normalize(word: str) -> str:
    return normalize("NFKC", word).strip()


class DefinitionService:
    def __init__(self, gateway: DictionaryGateway | None = None):
        self._gateway = gateway

    @property
    def gateway(self) -> DictionaryGateway:
        return (
            self._gateway
            if self._gateway is not None
            else gateway_module.dictionary_gateway
        )

    def lookup_definition(self, word: str) -> tuple[str | None, list[str]]:
        word = _normalize(word)
        senses = self.gateway.lookup_senses(word) if word else None
        return (None, []) if senses is None else (format_values(senses), senses)

    def lookup_short(self, word: str) -> ShortDef | None:
        word = _normalize(word)
        return self.gateway.lookup_short(word) if word else None

    def lookup_with_fallback(
        self, word: str, lemma: str | None = None
    ) -> tuple[ShortDef | None, list[str]]:
        word = _normalize(word)
        if not word:
            return None, []
        gateway = self.gateway
        entry = gateway.lookup_short(word)
        lemma = _normalize(lemma) if lemma else ""
        if entry is None and lemma and lemma != word:
            word = lemma
            entry = gateway.lookup_short(word)
        return entry, gateway.lookup_parts_of_speech(word)

    def lookup_priority(self, word: str) -> int:
        word = _normalize(word)
        return self.gateway.lookup_priority(word) if word else 0
