from fastapi import APIRouter
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.form.llm.llm_prompt_form import LLMPromptForm
from app.form.llm.translation_form import TranslationForm
from app.form.llm.tutor_chat_form import TutorChatForm
from app.form.llm.tutor_lesson_form import TutorLessonForm
from app.form.llm.voice_description_form import VoiceDescriptionForm
from app.model.llm.translation_response import TranslationResponse
from app.model.llm.tutor_chat import TutorChatResponse
from app.model.llm.tutor_lesson import TutorLessonResponse
from app.model.llm.voice_description_response import VoiceDescriptionResponse
from app.module.logging_module import logger
from app.service.llm import (
    llm_service,
    translation_service,
    tutor_chat_service,
    tutor_lesson_service,
    voice_description_service,
)

llm_routes = APIRouter(prefix="/api/llm", tags=["llm"])


@llm_routes.post("/generate")
def generate_response(payload: dict):
    try:
        form = LLMPromptForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        # Get response from the Sidecar via the service
        response_text = llm_service.prompt_llm(
            user_prompt=form.prompt,
            system_prompt=form.system_prompt,
            max_tokens=form.max_tokens,
        )

        return {"response": response_text}

    except Exception as e:  # noqa: BLE001
        logger.error(
            f"llm_controller.py.generate_response: LLM Generation failed: {e!s}"
        )
        return JSONResponse({"error": "Internal model error"}, status_code=500)


@llm_routes.post("/chat", response_model=TutorChatResponse)
def chat(payload: dict) -> TutorChatResponse | JSONResponse:
    try:
        form = TutorChatForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return {
            "response": tutor_chat_service.chat(
                messages=form.messages,
                jlpt_level=form.jlpt_level,
                register=form.register,
                mode=form.mode,
                target_item=form.target_item,
                known_words=form.known_words,
                max_tokens=form.max_tokens,
                partner_name=form.partner_name,
            )
        }
    except Exception as e:  # noqa: BLE001
        logger.error("Tutor chat failed: %s", e)
        return JSONResponse({"error": "Internal model error"}, status_code=500)


@llm_routes.post("/explain", response_model=TutorLessonResponse)
def explain(payload: dict) -> TutorLessonResponse | JSONResponse:
    try:
        form = TutorLessonForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return tutor_lesson_service.explain(
            messages=form.messages,
            jlpt_level=form.jlpt_level,
            register=form.register,
            mode=form.mode,
            target_item=form.target_item,
            max_tokens=form.max_tokens,
        )
    except Exception as e:  # noqa: BLE001
        logger.error("Tutor lesson failed: %s", e)
        return JSONResponse({"error": "Internal model error"}, status_code=500)


@llm_routes.get("/status")
def get_status() -> dict:
    return jsonable_encoder(llm_service.get_llm_status())


@llm_routes.post("/describe", response_model=VoiceDescriptionResponse)
def describe_voice(payload: dict) -> VoiceDescriptionResponse | JSONResponse:
    try:
        form = VoiceDescriptionForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return {
            "description": voice_description_service.describe_voice(
                form.text, form.language
            )
        }
    except Exception as e:  # noqa: BLE001
        logger.error("Voice description generation failed: %s", e)
        return JSONResponse(
            {"error": "Could not suggest a voice description"}, status_code=500
        )


@llm_routes.post("/translate", response_model=TranslationResponse)
def translate(payload: dict) -> TranslationResponse | JSONResponse:
    try:
        form = TranslationForm(payload)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)

    try:
        return {"translation": translation_service.translate(form.text)}
    except Exception as e:  # noqa: BLE001
        logger.warning("Translation unavailable: %s", type(e).__name__)
        return JSONResponse({"error": "Translation unavailable"}, status_code=500)
