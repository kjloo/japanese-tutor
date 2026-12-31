from unicodedata import normalize

from fugashi.fugashi import UnidicNode

from app.module.dictionary_module import wakati

_CONTENT_POS = {"名詞", "動詞", "形容詞", "形状詞", "副詞"}


def content_word_nodes(text: str) -> dict[str, UnidicNode]:
    words = {}
    for node in wakati(normalize("NFKC", text)):
        if node.feature.pos1 in _CONTENT_POS:
            words.setdefault(node.feature.orthBase or node.surface, node)
    return words


def extract_words(text: str) -> list[str]:
    return list(content_word_nodes(text))
