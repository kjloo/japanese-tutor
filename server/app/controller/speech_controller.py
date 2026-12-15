from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.controller.voice_profile_controller import profile_routes
from app.form.speech.generate_form import GenerateForm
from app.module.logging_module import logger
from app.service.speech import tts_service
from app.service.speech.language_service import LanguageService
from app.service.speech.voice_profile_repository import VoiceProfileRepository

speech_routes = APIRouter(prefix="/api/speech", tags=["speech"])
speech_routes.include_router(profile_routes)


@speech_routes.post("/generate")
def generate_speech(payload: dict):
    try:
        form = GenerateForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return tts_service.generate_speech(form.to_dict())
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:  # noqa: BLE001
        logger.error(
            f"speech_controller.py.generate_speech: TTS Generation failed: {e!s}"
        )
        return JSONResponse({"error": "Internal model error"}, status_code=500)


@speech_routes.get("/status")
def get_status() -> dict:
    return tts_service.get_tts_status()


@speech_routes.get("/characters")
def get_characters() -> dict:
    """Returns all character names together with their refs in a single response."""
    profiles = VoiceProfileRepository.configured().list()
    return {
        "characters": [
            {
                "name": profile.name,
                "refs": sorted(sample.mood for sample in profile.samples),
            }
            for profile in profiles
        ]
    }


@speech_routes.get("/languages")
def get_supported_languages() -> dict[str, list[str]]:
    return {"languages": LanguageService.get_supported_languages()}
