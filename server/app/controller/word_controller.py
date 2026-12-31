from fastapi import APIRouter

from app.service import word_service

word_routes = APIRouter(prefix="/api/word", tags=["word"])


@word_routes.post("/ignore-list/sync")
def sync_ignore_list(payload: dict) -> dict:
    words = word_service.update_from_anki(
        payload.get("deck_id"), payload.get("field_name")
    )
    return {"ignore_list": words}


@word_routes.post("/ignore-list/export")
def export_ignore_list() -> dict:
    """
    Export the ignore list to a file.
    """
    return {"ignore_list": word_service.export_to_file()}
