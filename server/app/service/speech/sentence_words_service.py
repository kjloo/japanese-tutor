from bisect import bisect_left, bisect_right
from itertools import accumulate
from unicodedata import normalize

from fugashi.fugashi import UnidicNode

from app.module.dictionary_module import wakati

_CONTENT_POS = {"名詞", "動詞", "形容詞", "形状詞", "副詞"}
_INFLECTABLE_POS = {"動詞", "形容詞", "形状詞"}


def _content_word_indexes(nodes: list[UnidicNode]) -> dict[str, int]:
    words = {}
    for index, node in enumerate(nodes):
        if node.feature.pos1 in _CONTENT_POS:
            words.setdefault(node.feature.orthBase or node.surface, index)
    return words


def _inflection_end(nodes: list[UnidicNode], index: int) -> int:
    if nodes[index].feature.pos1 not in _INFLECTABLE_POS:
        return index
    for following in range(index + 1, len(nodes)):
        node = nodes[following]
        if node.white_space:
            break
        feature = node.feature
        previous = nodes[index].feature
        if feature.pos1 == "助動詞" or (
            previous.pos1 == "形容詞"
            and (previous.cForm or "").startswith("連用形")
            and feature.pos1 == "形容詞"
            and feature.pos2 == "非自立可能"
            and feature.lemma == "無い"
        ):
            index = following
        elif feature.pos2 == "接続助詞" and node.surface in {"て", "で", "ば"}:
            return following
        else:
            break
    return index


def _decomposition_offsets(text: str) -> list[int]:
    return list(accumulate((len(normalize("NFKD", char)) for char in text), initial=0))


def content_word_forms(text: str) -> dict[str, tuple[UnidicNode, str]]:
    normalized = normalize("NFKC", text)
    nodes = wakati(normalized)
    spans = []
    end = 0
    for node in nodes:
        start = end + len(node.white_space)
        end = start + len(node.surface)
        spans.append((start, end))

    if normalized != text:
        # Normalized token boundaries and original text share NFKD offsets.
        original_offsets = _decomposition_offsets(text)
        normalized_offsets = _decomposition_offsets(normalized)

    words = {}
    for word, index in _content_word_indexes(nodes).items():
        start = spans[index][0]
        end = spans[_inflection_end(nodes, index)][1]
        if normalized != text:
            start = bisect_right(original_offsets, normalized_offsets[start]) - 1
            end = bisect_left(original_offsets, normalized_offsets[end])
        words[word] = (nodes[index], text[start:end])
    return words


def inflected_word_base(
    word: str, forms: dict[str, tuple[UnidicNode, str]]
) -> str | None:
    return next(
        (
            base
            for base, (node, written_form) in forms.items()
            if node.feature.pos1 in _INFLECTABLE_POS
            and normalize("NFKC", written_form) == word
        ),
        None,
    )


def extract_words(text: str) -> list[str]:
    return list(_content_word_indexes(wakati(normalize("NFKC", text))))
