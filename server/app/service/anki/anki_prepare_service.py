import re
from uuid import uuid4

from app.form.speech.generate_form import GenerateForm
from app.model.anki.anki_values import AnkiValues
from app.model.morphology.morph_token import MorphToken
from app.module.logging_module import logger
from app.service.dictionary.definition_service import DefinitionService
from app.service.llm import translation_service
from app.service.speech import sentence_words_service, tts_service
from app.service.speech.furigana_service import KATAKANA, add_furigana

definitions = DefinitionService()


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
    for base, (token, written_form) in forms.items():
        candidates[base] = _word_values(
            base, token, token.base_lemma, written_form=written_form
        )

    selected = sentence_words_service.select_word(word, forms)
    selected_values = None
    if selected is not None:
        if selected in candidates:
            selected_values = candidates[selected]
        else:
            token = sentence_words_service.lookup_single_token(selected)
            selected_values = _word_values(
                selected,
                token,
                written_form=selected if token and not token.inflection_type else None,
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


def _word_values(
    word: str,
    token: MorphToken | None,
    lemma: str | None = None,
    *,
    written_form: str | None = None,
) -> dict[str, str]:
    lookup, parts_of_speech = definitions.lookup_with_fallback(word, lemma)
    kana = (token.base_reading or token.reading) if token else None
    return AnkiValues(
        kanji=word,
        hiragana=(
            lookup.hiragana if lookup else (kana.translate(KATAKANA) if kana else None)
        ),
        romaji=lookup.romaji if lookup else None,
        definition=lookup.definition if lookup else None,
        part_of_speech=", ".join(parts_of_speech) or None,
        conjugation=written_form,
        pitch_accent=token.pitch_accent if token else None,
    ).to_dict()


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
