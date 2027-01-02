from bisect import bisect_left, bisect_right
from itertools import accumulate
from unicodedata import normalize

from app.gateway.morphology.morphology_gateway import MorphologyGateway
from app.model.morphology.morph_token import MorphToken
from app.module import gateway_module

_CONTENT_POS = {"名詞", "動詞", "形容詞", "形状詞", "副詞"}
_INFLECTABLE_POS = {"動詞", "形容詞", "形状詞"}
type WordForms = dict[str, tuple[MorphToken, str]]


def _content_word_indexes(nodes: list[MorphToken]) -> dict[str, int]:
    words = {}
    for index, node in enumerate(nodes):
        if node.part_of_speech in _CONTENT_POS:
            words.setdefault(node.base_form or node.surface, index)
    return words


def _inflection_end(nodes: list[MorphToken], index: int) -> int:
    if nodes[index].part_of_speech not in _INFLECTABLE_POS:
        return index
    for following in range(index + 1, len(nodes)):
        node = nodes[following]
        if node.whitespace:
            break
        previous = nodes[index]
        if node.part_of_speech == "助動詞" or (
            previous.part_of_speech == "形容詞"
            and (previous.inflection_form or "").startswith("連用形")
            and node.part_of_speech == "形容詞"
            and node.part_of_speech_detail == "非自立可能"
            and node.lemma == "無い"
        ):
            index = following
        elif node.part_of_speech_detail == "接続助詞" and node.surface in {
            "て",
            "で",
            "ば",
        }:
            return following
        else:
            break
    return index


def _decomposition_offsets(text: str) -> list[int]:
    return list(accumulate((len(normalize("NFKD", char)) for char in text), initial=0))


def _tokenize(text: str, gateway: MorphologyGateway | None) -> list[MorphToken]:
    return (
        gateway if gateway is not None else gateway_module.morphology_gateway
    ).tokenize(text)


def content_word_forms(
    text: str, *, gateway: MorphologyGateway | None = None
) -> WordForms:
    normalized = normalize("NFKC", text)
    nodes = _tokenize(normalized, gateway)
    spans = []
    end = 0
    for node in nodes:
        start = end + len(node.whitespace)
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


def extract_words(text: str, *, gateway: MorphologyGateway | None = None) -> list[str]:
    return list(_content_word_indexes(_tokenize(normalize("NFKC", text), gateway)))


def _verb_base(word: str, forms: WordForms) -> str | None:
    return next(
        (
            base
            for base, (token, written_form) in forms.items()
            if token.part_of_speech == "動詞"
            and normalize("NFKC", written_form) == word
        ),
        None,
    )


def select_word(
    word: str | None, forms: WordForms, *, gateway: MorphologyGateway | None = None
) -> str | None:
    if not word:
        return next(iter(forms), None)
    selected = normalize("NFKC", word)
    if selected in forms:
        return selected
    return (
        _verb_base(selected, forms)
        or _verb_base(selected, content_word_forms(selected, gateway=gateway))
        or selected
    )


def lookup_single_token(
    word: str, *, gateway: MorphologyGateway | None = None
) -> MorphToken | None:
    tokens = _tokenize(word, gateway)
    return tokens[0] if len(tokens) == 1 else None
