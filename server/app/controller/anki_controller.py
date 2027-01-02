from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.form.anki.anki_card_form import AnkiCardForm
from app.form.anki.anki_prepare_form import AnkiPrepareForm
from app.form.anki.anki_settings_form import AnkiSettingsForm
from app.model.anki.anki_settings import AnkiSource
from app.module.config_module import config
from app.module.logging_module import logger
from app.service.anki import (
    anki_exporter,
    anki_prepare_service,
    anki_service,
    anki_settings_service,
)
from app.util.exceptions import ServiceError

anki_routes = APIRouter(prefix="/api/anki", tags=["anki"])


@anki_routes.post("/prepare")
def prepare_anki_values(payload: dict) -> dict:
    form = AnkiPrepareForm(payload)
    return anki_prepare_service.prepare(
        form.sentence,
        form.word,
        include_translation=form.include_translation,
        include_word_audio=form.include_word_audio,
        word_audio_voice=form.word_audio_voice,
    )


@anki_routes.get("/decks")
def get_decks() -> dict:
    return {"decks": anki_service.get_deck_names()}


@anki_routes.get("/models")
def get_models() -> dict:
    logger.debug("Fetching Anki models")
    models = anki_service.get_model_names()
    logger.debug(f"Retrieved models: {models}")
    return {"models": models}


@anki_routes.get("/models/{model_id}/fields")
def get_model_fields(model_id: int) -> dict:
    return {"fields": anki_service.get_model_fields(model_id)}


@anki_routes.get("/decks/{deck_id}/cards")
def get_cards_in_deck(deck_id: int) -> dict:
    cards = anki_service.get_cards_in_deck(deck_id, config.ANKI_FIELD_NAME)
    return {"cards": cards}


@anki_routes.post("/decks/{deck_id}/cards")
def create_card_in_deck(deck_id: int, payload: dict):
    try:
        form = AnkiCardForm(deck_id, payload)
        resp = anki_service.create_card_in_deck(form.to_req())
    except anki_exporter.DuplicateAnkiNoteError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except ServiceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)
    return {"note": resp}


@anki_routes.get("/decks/{deck_id}/notes")
def get_update_targets(
    deck_id: int, query: str = "", model_id: int | None = None, reading: str = ""
):
    try:
        return {"notes": anki_exporter.find_notes(deck_id, query, model_id, reading)}
    except anki_exporter.AnkiNoteNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except ServiceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)


@anki_routes.put("/decks/{deck_id}/cards/{note_id}")
def update_card(deck_id: int, note_id: int, payload: dict):
    try:
        form = AnkiCardForm(deck_id, payload)
        fields = anki_exporter.update_card(form.to_req(), note_id)
        return {"note": note_id, "fields": fields}
    except anki_exporter.AnkiNoteNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except ServiceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)


@anki_routes.get("/configs/fields")
def get_anki_config_fields(source: str | None = None) -> dict:
    return {
        "fields": anki_settings_service.get_anki_config_fields(
            AnkiSource(source) if source is not None else None
        )
    }


@anki_routes.get("/configs")
def get_anki_configs(source: str | None = None) -> dict:
    configs = anki_settings_service.get_anki_configs(
        AnkiSource(source) if source is not None else None
    )
    return {"configs": [config.to_dict() for config in configs]}


@anki_routes.get("/configs/{config_id}")
def get_anki_config(config_id: str):
    anki_config = anki_settings_service.get_anki_config(config_id)
    if not anki_config:
        return JSONResponse({"error": "Configuration not found"}, status_code=404)
    return {"config": anki_config.to_dict()}


@anki_routes.post("/configs")
def save_anki_config(payload: dict) -> dict:
    form = AnkiSettingsForm(payload)
    saved = anki_settings_service.save_anki_config(form.to_model())
    return {
        "message": "Anki configuration saved successfully.",
        "config": saved.to_dict(),
    }
