from unicodedata import normalize

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.controller.voice_profile_controller import learner_routes, profile_routes
from app.form.speech.generate_form import GenerateForm
from app.form.speech.sentence_words_form import SentenceWordsForm
from app.form.speech.session_voice_form import SessionVoiceForm
from app.form.speech.translation_form import TranslationForm
from app.model.speech.translation_response import TranslationResponse
from app.module.dictionary_module import dictionary
from app.module.logging_module import logger
from app.service.speech import sentence_words_service, translation_service, tts_service
from app.service.speech.furigana_service import add_furigana
from app.service.speech.language_service import LanguageService
from app.service.speech.voice_profile_repository import ProfileNotFound
from app.util.exceptions import ServiceError

speech_routes = APIRouter(prefix="/api/speech", tags=["speech"])
speech_routes.include_router(profile_routes)
speech_routes.include_router(learner_routes)


@speech_routes.get("/definition")
def get_definition(word: str) -> dict[str, str | None]:
    word = normalize("NFKC", word).strip()
    entry = dictionary.short_lookup(word) if word else None
    return {"definition": entry.definition if entry else None}


@speech_routes.post("/furigana")
def format_furigana(payload: dict):
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return JSONResponse(
            {"error": "Text must be a non-blank string"}, status_code=400
        )
    return {"text": add_furigana(text)}


@speech_routes.post("/words", response_model=dict[str, list[str]])
def get_sentence_words(payload: dict) -> dict[str, list[str]] | JSONResponse:
    try:
        form = SentenceWordsForm(payload)
    except TypeError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"words": sentence_words_service.extract_words(form.text)}


@speech_routes.post("/translate", response_model=TranslationResponse)
def translate(payload: dict) -> TranslationResponse | JSONResponse:
    try:
        form = TranslationForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return {"translation": translation_service.translate(form.text)}
    except ServiceError:
        return JSONResponse({"error": "Translation unavailable"}, status_code=503)


@speech_routes.post("/generate")
def generate_speech(payload: dict):
    try:
        form = GenerateForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return tts_service.generate_speech(form.to_dict())
    except ProfileNotFound as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:  # noqa: BLE001
        logger.error(
            f"speech_controller.py.generate_speech: TTS Generation failed: {e!s}"
        )
        return JSONResponse({"error": "Internal model error"}, status_code=500)


@speech_routes.post("/session-voice", status_code=201)
def create_session_voice(payload: dict):
    try:
        form = SessionVoiceForm(payload)
        return tts_service.create_session_voice(
            form.instruct, form.lang, form.seed_text
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except ServiceError as exc:
        logger.error(f"Session voice generation failed: {exc}")
        return JSONResponse({"error": str(exc)}, status_code=502)


@speech_routes.get("/status")
def get_status() -> dict:
    return tts_service.get_tts_status()


@speech_routes.get("/languages")
def get_supported_languages() -> dict[str, list[str]]:
    return {"languages": LanguageService.get_supported_languages()}
