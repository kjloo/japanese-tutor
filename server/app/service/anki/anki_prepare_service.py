import re
from unicodedata import normalize
from uuid import uuid4

from fugashi.fugashi import UnidicNode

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
    forms = sentence_words_service.content_word_forms(sentence)
    candidates = {}
    for base, (node, written_form) in forms.items():
        feature = node.feature
        lemma = (feature.lemma or base).partition("-")[0]
        candidates[base] = _word_values(base, feature, lemma, written_form=written_form)

    selected = normalize("NFKC", word) if word else next(iter(candidates), None)
    selected_values = None
    if selected is not None:
        if selected not in candidates:
            selected = (
                _verb_base(selected, forms)
                or _verb_base(
                    selected, sentence_words_service.content_word_forms(selected)
                )
                or selected
            )
        if selected in candidates:
            selected_values = candidates[selected]
        else:
            nodes = wakati(selected)
            feature = nodes[0].feature if len(nodes) == 1 else None
            selected_values = _word_values(
                selected,
                feature,
                written_form=(
                    selected
                    if feature and not _feature_value(feature, "cType")
                    else None
                ),
            )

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


def _verb_base(word: str, forms: dict[str, tuple[UnidicNode, str]]) -> str | None:
    return next(
        (
            base
            for base, (node, written_form) in forms.items()
            if node.feature.pos1 == "動詞" and normalize("NFKC", written_form) == word
        ),
        None,
    )


def _word_values(
    word: str,
    feature,
    lemma: str | None = None,
    *,
    written_form: str | None = None,
) -> dict[str, str]:
    lookup_word = word
    lookup = dictionary.short_lookup(lookup_word)
    if lookup is None and lemma and lemma != word:
        lookup_word = lemma
        lookup = dictionary.short_lookup(lookup_word)
    kana = (feature.kanaBase or feature.kana) if feature else None
    part_of_speech = ", ".join(dictionary.lookup_parts_of_speech(lookup_word))
    return AnkiValues(
        kanji=word,
        hiragana=(
            lookup.hiragana
            if lookup
            else (kana.translate(KATAKANA) if kana and kana != "*" else None)
        ),
        romaji=lookup.romaji if lookup else None,
        definition=lookup.definition if lookup else None,
        part_of_speech=part_of_speech or None,
        conjugation=written_form,
        pitch_accent=_feature_value(feature, "aType"),
    ).to_dict()


def _feature_value(feature, key: str) -> str | None:
    value = getattr(feature, key, None)
    return value if value and value.strip() and value.strip() != "*" else None


def _generate_word_audio(word: str, voice: dict) -> str | None:
    try:
        stem = re.sub(r"[^\w-]+", "-", word).strip("-")[:32]
        filename = "-".join(part for part in ("anki-word", stem, uuid4().hex) if part)
        form = GenerateForm({**voice, "text": word, "filename": filename})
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
