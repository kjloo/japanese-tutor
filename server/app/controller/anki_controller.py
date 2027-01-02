from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.form.anki.anki_card_form import AnkiCardForm
from app.form.anki.anki_prepare_form import AnkiPrepareForm
from app.form.anki.anki_settings_form import AnkiSettingsForm
from app.model.anki.anki_settings import AnkiSettings, AnkiSource
from app.module.config_module import config
from app.module.logging_module import logger
from app.repository.anki.anki_config_conflict_error import AnkiConfigConflictError
from app.service.anki import (
    anki_prepare_service,
    anki_service,
    anki_settings_service,
)
from app.service.anki.anki_note_not_found_error import AnkiNoteNotFoundError
from app.service.anki.duplicate_anki_note_error import DuplicateAnkiNoteError
from app.util.exceptions import ServiceError

anki_routes = APIRouter(prefix="/api/anki", tags=["anki"])


def _serialize_anki_config(settings: AnkiSettings) -> dict:
    return {"_id": settings.id, **settings.model_dump(mode="json", exclude={"id"})}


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
    except DuplicateAnkiNoteError as exc:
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
        return {"notes": anki_service.find_notes(deck_id, query, model_id, reading)}
    except AnkiNoteNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except ServiceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)


@anki_routes.put("/decks/{deck_id}/cards/{note_id}")
def update_card(deck_id: int, note_id: int, payload: dict):
    try:
        form = AnkiCardForm(deck_id, payload)
        fields = anki_service.update_card(form.to_req(), note_id)
        return {"note": note_id, "fields": fields}
    except AnkiNoteNotFoundError as exc:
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
    return {"configs": [_serialize_anki_config(config) for config in configs]}


@anki_routes.get("/configs/{config_id}")
def get_anki_config(config_id: str):
    anki_config = anki_settings_service.get_anki_config(config_id)
    if not anki_config:
        return JSONResponse({"error": "Configuration not found"}, status_code=404)
    return {"config": _serialize_anki_config(anki_config)}


@anki_routes.post("/configs", response_model=dict)
def save_anki_config(payload: dict) -> dict | JSONResponse:
    form = AnkiSettingsForm(payload)
    try:
        saved = anki_settings_service.save_anki_config(form.to_model())
    except AnkiConfigConflictError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    return {
        "message": "Anki configuration saved successfully.",
        "config": _serialize_anki_config(saved),
    }
