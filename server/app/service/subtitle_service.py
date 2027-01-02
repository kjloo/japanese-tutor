from collections.abc import Generator

from app.model.morphology.morph_token import MorphToken
from app.module import gateway_module
from app.module.logging_module import logger
from app.service import word_service

_IGNORE_POS = {"助動詞", "補助記号", "助詞"}


def style_subtitles(subtitles: list[str]) -> list[str]:
    styled_subtitles = []
    block = []

    for line in subtitles:
        if not line.strip() or line.startswith(("WEBVTT", "Kind:", "Language:")):
            styled_subtitles.append(line)
            continue

        if "-->" in line:
            # New timestamp found, flush previous block
            styled_subtitles.append("".join(block))
            block = []
            styled_subtitles.append(line)
        else:
            block.append(_style_subtitle(line))

    # Flush the last block if present
    styled_subtitles.append("".join(block))

    return [line for line in styled_subtitles if line.strip()]


def _style_subtitle(line: str) -> str:
    for word_content in gateway_module.morphology_gateway.tokenize(line):
        if _filter_word(word_content):
            continue
        spelling = word_content.spelling
        if spelling is None:
            logger.warning(f"Word content has no orth: {word_content}")
            continue
        line = line.replace(
            spelling,
            f"<span class='new-word'>{spelling}</span>",
        )
    return line


def get_base_words(sentence: str) -> Generator[str | None, None, None]:
    for word_content in gateway_module.morphology_gateway.tokenize(sentence):
        if _filter_word(word_content):
            continue
        yield word_content.base_form


def _filter_word(word_content: MorphToken) -> bool:
    ignore_list: set[str] = word_service.get_ignore_list()
    if word_content.base_form in ignore_list:
        return True
    return word_content.part_of_speech in _IGNORE_POS
