from dataclasses import dataclass
from functools import lru_cache
from unicodedata import normalize

from app.model.llm.tutor_chat import JLPTLevel
from app.model.morphology.morph_token import lemma_stem
from app.module import gateway_module
from app.service.dictionary.definition_service import DefinitionService

definitions = DefinitionService()

LESS_COMMON_WORD_BUDGET = 2
# Bundled JMdict export priority bands, not official JLPT vocabulary labels.
_MIN_PRIORITY = {
    JLPTLevel.N5: 610,
    JLPTLevel.N4: 600,
    JLPTLevel.N3: 500,
    JLPTLevel.N2: 200,
    JLPTLevel.N1: 100,
}
_CONTENT_POS = {"名詞", "動詞", "形容詞", "形状詞", "副詞"}
_FUNCTION_WORDS = {
    "ある",
    "いる",
    "する",
    "なる",
    "できる",
    "おる",
    "ござる",
    "御座る",
    "しれる",
    "知れる",
    "こと",
    "もの",
    "ところ",
    "ため",
    "そう",
    "よう",
    "これ",
    "それ",
    "あれ",
    "どれ",
    "ここ",
    "そこ",
    "あそこ",
    "どこ",
    "いつ",
    "何",
}


@dataclass(frozen=True)
class NPlusOneAnalysis:
    content_words: list[str]
    known_used: list[str]
    level_familiar_used: list[str]
    unknown_words: list[str]
    max_new_words: int

    @property
    def is_n_plus_one(self) -> bool:
        return len(self.unknown_words) <= self.max_new_words


def _content_lemmas(text: str) -> dict[str, str]:
    lemmas: dict[str, str] = {}
    for token in gateway_module.morphology_gateway.tokenize(normalize("NFKC", text)):
        base = token.base_form or token.surface
        lemma = token.lemma or base
        if (
            token.part_of_speech not in _CONTENT_POS
            or token.part_of_speech_detail == "数詞"
            or base.isnumeric()
            or base in _FUNCTION_WORDS
            or lemma in _FUNCTION_WORDS
        ):
            continue
        lemmas.setdefault(lemma.casefold(), base)
    return lemmas


@lru_cache(maxsize=8192)
def _priority(word: str) -> int:
    return definitions.lookup_priority(word)


def _is_level_familiar(key: str, base: str, jlpt_level: JLPTLevel) -> bool:
    # UniDic may normalize a spelling (or a potential verb) to a shared lemma.
    # Ignore UniDic's sense suffix when looking up the normalized headword.
    return max(_priority(base), _priority(lemma_stem(key))) >= _MIN_PRIORITY[jlpt_level]


def analyze_n_plus_one(
    reply: str,
    known_words: set[str] | list[str],
    learner_messages: list[str],
    target_item: str | None = None,
    jlpt_level: JLPTLevel = JLPTLevel.N5,
) -> NPlusOneAnalysis:
    content = _content_lemmas(reply)
    known = {lemma for word in known_words for lemma in _content_lemmas(word)}
    allowed = known | {
        lemma for message in learner_messages for lemma in _content_lemmas(message)
    }
    if target_item:
        allowed.update(_content_lemmas(target_item))
    level_familiar = {
        lemma
        for lemma, base in content.items()
        if lemma not in allowed and _is_level_familiar(lemma, base, jlpt_level)
    }
    allowed.update(level_familiar)
    return NPlusOneAnalysis(
        content_words=list(content.values()),
        known_used=[base for lemma, base in content.items() if lemma in known],
        level_familiar_used=[
            base for lemma, base in content.items() if lemma in level_familiar
        ],
        unknown_words=[base for lemma, base in content.items() if lemma not in allowed],
        max_new_words=LESS_COMMON_WORD_BUDGET,
    )
