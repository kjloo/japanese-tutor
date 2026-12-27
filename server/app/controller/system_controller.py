from fastapi import APIRouter

from app.module.config_module import config

system_routes = APIRouter(prefix="/api/system", tags=["system"])


@system_routes.get("/capabilities")
def get_capabilities() -> dict[str, bool]:
    enabled = config.LLM_CONFIG.model_features_enabled
    return {
        "chat": enabled,
        "tts": enabled,
        "stt": enabled and config.STT_CONFIG.enabled,
    }
