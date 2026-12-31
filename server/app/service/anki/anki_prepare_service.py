from unicodedata import normalize
from uuid import uuid4

from app.form.speech.generate_form import GenerateForm
from app.model.anki.anki_values import AnkiValues
from app.module.dictionary_module import dictionary, wakati
from app.module.logging_module import logger
from app.service.llm import translation_service
from app.service.speech import sentence_words_service, tts_service
from app.service.speech.furigana_service import KATAKANA, add_furigana


def prepare(
    sentence: str,
    word: str | None = None,
    *,
    include_translation: bool = False,
    include_word_audio: bool = False,
    word_audio_voice: dict | None = None,
) -> dict:
    candidates = {}
    for base, node in sentence_words_service.content_word_nodes(sentence).items():
        feature = node.feature
        lemma = (feature.lemma or base).partition("-")[0]
        candidates[base] = _word_values(base, feature, lemma)

    selected = normalize("NFKC", word) if word else next(iter(candidates), None)
    selected_values = candidates.get(selected)
    if selected is not None and selected_values is None:
        nodes = list(wakati(selected))
        feature = nodes[0].feature if len(nodes) == 1 else None
        selected_values = _word_values(selected, feature)

    furigana = add_furigana(sentence) if sentence else ""
    translation = _translate(sentence) if include_translation and sentence else None
    values = AnkiValues(
        sentence=sentence, sentence_furigana=furigana, translation=translation
    ).to_dict()
    if selected_values:
        values.update(selected_values)
    return {
        "sentence_furigana": furigana,
        "translation": translation,
        "words": [{"word": key, "values": value} for key, value in candidates.items()],
        "selected_word": selected,
        "word_audio_filename": (
            _generate_word_audio(selected, word_audio_voice)
            if include_word_audio and selected and word_audio_voice
            else None
        ),
        "values": values,
    }


def _word_values(word: str, feature, lemma: str | None = None) -> dict[str, str]:
    lookup = dictionary.short_lookup(word)
    if lookup is None and lemma and lemma != word:
        lookup = dictionary.short_lookup(lemma)
    kana = (feature.kanaBase or feature.kana) if feature else None
    conjugation_type = _feature_value(feature, "cType")
    conjugation_form = _feature_value(feature, "cForm")
    return AnkiValues(
        kanji=word,
        hiragana=(
            lookup.hiragana
            if lookup
            else (kana.translate(KATAKANA) if kana and kana != "*" else None)
        ),
        romaji=lookup.romaji if lookup else None,
        definition=lookup.definition if lookup else None,
        part_of_speech=feature.pos1 if feature else None,
        conjugation=(
            f"{conjugation_type} ({conjugation_form})"
            if conjugation_type and conjugation_form
            else None
        ),
        pitch_accent=_feature_value(feature, "aType"),
    ).to_dict()


def _feature_value(feature, key: str) -> str | None:
    value = getattr(feature, key, None)
    return value if value and value.strip() and value.strip() != "*" else None


def _generate_word_audio(word: str, voice: dict) -> str | None:
    try:
        form = GenerateForm(
            {**voice, "text": word, "filename": f"anki-word-{uuid4().hex}"}
        )
        return tts_service.generate_speech(form.to_dict())["filename"]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Anki word audio unavailable: %s", type(exc).__name__)
        return None


def _translate(sentence: str) -> str | None:
    try:
        return translation_service.translate(sentence)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Anki translation unavailable: %s", type(exc).__name__)
        return None
