import re
from base64 import b64encode
from typing import Any
from urllib.parse import unquote, unquote_plus, urlsplit, urlunsplit

import requests

from app.gateway.anki.anki_connect_error import AnkiConnectError
from app.gateway.anki.anki_duplicate_note_error import AnkiDuplicateNoteError
from app.gateway.anki.anki_gateway import AnkiGateway
from app.gateway.anki.anki_model import AnkiModel
from app.gateway.anki.anki_note import AnkiNote
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.gateway.anki.anki_note_preflight import AnkiNotePreflight
from app.module.logging_module import logger
from app.util.exceptions import ServiceError

ANKI_VERSION = 6
_KANJI_RUN = re.compile(r"([々〆〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323AF]+)")
_FURIGANA_READING = r"\[[ぁ-ゖゝゞァ-ヺヽヾー]+\]"


class AnkiConnectGateway(AnkiGateway):
    def __init__(self, server_url: str):
        self._server_url = server_url

    def get_decks(self) -> dict[str, int]:
        decks = self._post("deckNamesAndIds")
        if not isinstance(decks, dict):
            raise ServiceError("Invalid AnkiConnect deck response")
        return decks

    def get_models(self) -> dict[str, int]:
        return self._post("modelNamesAndIds")

    def find_models_by_ids(self, model_ids: list[int]) -> list[AnkiModel]:
        models = self._post("findModelsById", {"modelIds": model_ids})
        if not models:
            return []
        if not isinstance(models, list) or any(
            not isinstance(model, dict)
            or not isinstance(model.get("id"), int)
            or not isinstance(model.get("name"), str)
            for model in models
        ):
            raise ServiceError("Invalid AnkiConnect model details")
        return [AnkiModel(model["id"], model["name"]) for model in models]

    def get_model_fields(self, model_name: str) -> list[str]:
        return self._post("modelFieldNames", {"modelName": model_name})

    def find_cards(self, deck_name: str) -> list[int]:
        return self._post("findCards", {"query": f'deck:"{deck_name}"'})

    def cards_to_notes(self, card_ids: list[int]) -> list[int]:
        return self._post("cardsToNotes", {"cards": card_ids})

    def find_notes(self, deck_name: str, query: str = "") -> list[int]:
        search = _search_literal(f"deck:{deck_name}")
        if query := query.strip():
            search += " " + _search_note_text(query)
        notes = self._post("findNotes", {"query": search})
        if not isinstance(notes, list):
            raise ServiceError("Invalid AnkiConnect note search response")
        return notes

    def get_notes_info(self, note_ids: list[int]) -> list[AnkiNote]:
        notes = self._post("notesInfo", {"notes": note_ids})
        if not isinstance(notes, list) or any(
            not isinstance(note, dict) for note in notes
        ):
            raise ServiceError("Invalid AnkiConnect note details")
        return [_decode_note(note) for note in notes if note]

    def get_card_decks(self, card_ids: list[int]) -> dict[str, list[int]]:
        decks = self._post("getDecks", {"cards": card_ids})
        if not isinstance(decks, dict):
            raise ServiceError("Invalid AnkiConnect card deck response")
        return decks

    def can_add_note(self, draft: AnkiNoteDraft) -> AnkiNotePreflight:
        result = self._post(
            "canAddNotesWithErrorDetail", {"notes": [_encode_draft(draft)]}
        )
        if (
            not isinstance(result, list)
            or len(result) != 1
            or not isinstance(result[0], dict)
            or not isinstance(result[0].get("canAdd"), bool)
        ):
            raise ServiceError("Invalid response from AnkiConnect note preflight")
        allowed = result[0]["canAdd"]
        detail = result[0].get("error")
        if not allowed and detail and "duplicate" in str(detail).casefold():
            raise AnkiDuplicateNoteError(str(detail))
        return AnkiNotePreflight(allowed, str(detail) if detail else None)

    def add_note(self, draft: AnkiNoteDraft) -> int:
        try:
            note_id = self._post("addNote", {"note": _encode_draft(draft)})
        except AnkiConnectError as exc:
            if "duplicate" not in exc.detail.casefold():
                raise
            confirmed = (
                exc.detail.casefold() == "cannot create note because it is a duplicate"
            )
            raise AnkiDuplicateNoteError(str(exc), confirmed=confirmed) from exc
        if not note_id:
            raise ValueError("Failed to create card in Anki")
        return note_id

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        self._post("updateNoteFields", {"note": {"id": note_id, "fields": fields}})

    def media_exists(self, filename: str) -> bool:
        return self._post("retrieveMediaFile", {"filename": filename}) is not False

    def store_media_file(self, filename: str, data: bytes) -> str:
        stored_name = self._post(
            "storeMediaFile",
            {
                "filename": filename,
                "data": b64encode(data).decode("ascii"),
                "deleteExisting": False,
            },
        )
        if not stored_name:
            raise ValueError("Failed to store audio in Anki")
        return stored_name

    def delete_media_file(self, filename: str) -> None:
        self._post("deleteMediaFile", {"filename": filename})

    def open_note_in_gui(self, note_id: int) -> None:
        self._post("guiEditNote", {"note": note_id})

    def _post(self, action: str, params: dict | None = None) -> Any:
        payload = _anki_payload(action, params)
        logger.info("Sending %s request to Anki", action)
        try:
            response = requests.post(self._server_url, json=payload)
            if response.status_code != 200:
                raise ServiceError(
                    f"Anki server error: {response.status_code} - {response.text}"
                )
            body = response.json()
        except requests.RequestException as e:
            server_url = _safe_server_url(self._server_url)
            detail = _sanitize_transport_detail(str(e), self._server_url, server_url)
            logger.error("Anki server request to %s failed: %s", server_url, detail)
            raise ServiceError(
                "Could not confirm the result from AnkiConnect "
                f"at {server_url}: {detail}"
            ) from e
        if not isinstance(body, dict) or not {"result", "error"} <= body.keys():
            raise ServiceError("Invalid response from AnkiConnect")
        if body["error"] is not None:
            if body["result"] is not None:
                raise ServiceError("Inconsistent result and error from AnkiConnect")
            raise AnkiConnectError(str(body["error"]))
        return body["result"]


def _safe_server_url(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<invalid URL>"
    netloc = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


_URL_PATTERN = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://\S+")


def _sanitize_transport_detail(detail: str, raw_url: str, safe_url: str) -> str:
    sanitized = detail.replace(raw_url, safe_url)
    trimmed_url = raw_url.strip()
    if trimmed_url:
        sanitized = sanitized.replace(trimmed_url, safe_url)
    sanitized = _URL_PATTERN.sub(
        lambda match: _safe_server_url(match.group(0)), sanitized
    )
    for secret in sorted(_sensitive_url_values(raw_url), key=len, reverse=True):
        sanitized = sanitized.replace(secret, "<redacted>")
    return sanitized


def _sensitive_url_values(url: str) -> set[str]:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return set()
    values = set()
    if "@" in parts.netloc:
        userinfo = parts.netloc.rsplit("@", 1)[0]
        for value in userinfo.split(":", 1):
            values.update((value, unquote(value)))
    for pair in parts.query.split("&"):
        if not pair:
            continue
        value = pair.split("=", 1)[1] if "=" in pair else pair
        values.update((value, unquote_plus(value)))
    return {value for value in values if value}


def _encode_draft(draft: AnkiNoteDraft) -> dict:
    return {
        "deckName": draft.deck_name,
        "modelName": draft.model_name,
        "fields": draft.fields,
        "tags": draft.tags,
    }


def _decode_note(note: dict) -> AnkiNote:
    note_id = note.get("noteId")
    model_name = note.get("modelName")
    fields = note.get("fields")
    cards = note.get("cards", [])
    if (
        not isinstance(note_id, int)
        or not isinstance(model_name, str)
        or not isinstance(cards, list)
        or any(not isinstance(card, int) for card in cards)
        or not isinstance(fields, dict)
        or any(
            not isinstance(name, str)
            or not isinstance(field, dict)
            or not isinstance(field.get("value"), str)
            for name, field in fields.items()
        )
    ):
        raise ServiceError("Invalid AnkiConnect note details")
    return AnkiNote(
        note_id,
        model_name,
        {name: field["value"] for name, field in fields.items()},
        cards,
    )


def _search_literal(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _search_note_text(text: str) -> str:
    literal = _search_literal(text)
    parts = _KANJI_RUN.split(text)
    if len(parts) == 1 or parts == ["", text, ""]:
        return literal

    pattern = "".join(
        (
            f"(?:{part}| ?{part}{_FURIGANA_READING})"
            if index % 2
            else re.escape(part).replace('"', r"\x{22}")
        )
        for index, part in enumerate(parts)
    )
    return f'({literal} OR "re:{pattern}")'


def _anki_payload(action: str, params: dict | None = None) -> dict:
    """
    Create a payload for Anki API requests.
    :param action: The action to perform (e.g., "addNote").
    :param params: Additional parameters for the action.
    :return: A dictionary representing the payload.
    """
    payload = {
        "action": action,
        "version": ANKI_VERSION,
    }
    if params:
        payload["params"] = params
    return payload
