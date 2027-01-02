import re

from app.gateway.morphology.morphology_gateway import MorphologyGateway
from app.model.morphology.morph_token import MorphToken
from app.module import gateway_module

KANJI = re.compile(r"[々〆〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323AF]+")
KATAKANA = str.maketrans(
    {
        code: code - 0x60
        for code in (*range(ord("ァ"), ord("ヶ") + 1), ord("ヽ"), ord("ヾ"))
    }
)
HIRAGANA = re.compile(r"[ぁ-ゖゝゞー]+")


def _furigana_block(surface: str, reading: str) -> str:
    return f" {surface}[{reading}]"


def _annotate(surface: str, reading: str) -> str:
    kanji = list(KANJI.finditer(surface))
    if not kanji or not HIRAGANA.fullmatch(reading):
        return surface

    prefix, suffix = surface[: kanji[0].start()], surface[kanji[-1].end() :]
    if not reading.startswith(prefix) or not reading.endswith(suffix):
        return _furigana_block(surface, reading)

    position = len(prefix)
    end = len(reading) - len(suffix)
    parts = [prefix]
    for index, match in enumerate(kanji):
        if index + 1 == len(kanji):
            kana, stop = suffix, end
        else:
            kana = surface[match.end() : kanji[index + 1].start()]
            stop = reading.find(kana, position + 1, end)
        if stop <= position:
            return _furigana_block(surface, reading)
        parts.extend((_furigana_block(match[0], reading[position:stop]), kana))
        position = stop + len(kana)
    return "".join(parts)


def _reading(node: MorphToken) -> str:
    return (node.reading or node.pronunciation or "").translate(KATAKANA)


def add_furigana(text: str, *, gateway: MorphologyGateway | None = None) -> str:
    compact = "".join(text.split())
    if not compact:
        return ""

    gateway = gateway if gateway is not None else gateway_module.morphology_gateway
    nodes = gateway.tokenize(compact)
    parts = []
    index = 0
    while index < len(nodes):
        node = nodes[index]
        index += 1
        surface = node.surface
        if not KANJI.search(surface):
            parts.append(surface)
            continue

        reading = _reading(node)
        if (
            KANJI.fullmatch(surface)
            and node.part_of_speech == "接頭辞"
            and HIRAGANA.fullmatch(reading)
            and index < len(nodes)
            and KANJI.fullmatch(nodes[index].surface)
        ):
            next_reading = _reading(nodes[index])
            if HIRAGANA.fullmatch(next_reading):
                surface += nodes[index].surface
                reading += next_reading
                index += 1

        # Keep vowel-stem passive forms together across UniDic auxiliary tokens.
        if (
            (node.inflection_type or "").startswith(("上一段", "下一段"))
            and index < len(nodes)
            and nodes[index].inflection_type == "助動詞-レル"
            and nodes[index].surface.startswith("られ")
            and HIRAGANA.fullmatch(reading)
        ):
            while index < len(nodes) and nodes[index].part_of_speech == "助動詞":
                auxiliary = nodes[index]
                auxiliary_reading = _reading(auxiliary)
                if not HIRAGANA.fullmatch(auxiliary_reading):
                    break
                surface += auxiliary.surface
                reading += auxiliary_reading
                index += 1
            parts.append(_furigana_block(surface, reading))
        else:
            parts.append(_annotate(surface, reading))

    return "".join(parts).removeprefix(" ")
