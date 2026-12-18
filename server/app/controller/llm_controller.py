from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.form.llm.llm_prompt_form import LLMPromptForm
from app.module.logging_module import logger
from app.service.llm import llm_service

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


@llm_routes.get("/status")
def get_status() -> dict:
    return llm_service.get_llm_status()


@llm_routes.post("/voice-description")
def suggest_voice_description(payload: dict):
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return JSONResponse({"error": "Text to speak is required"}, status_code=400)

    try:
        return {"description": llm_service.suggest_voice_description(text.strip())}
    except Exception as e:  # noqa: BLE001
        logger.error("Voice description generation failed: %s", e)
        return JSONResponse(
            {"error": "Could not suggest a voice description"}, status_code=500
        )
