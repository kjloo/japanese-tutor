from base64 import b64encode
from pathlib import Path
from uuid import uuid4

from app.gateway.anki import anki_gateway
from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.model.anki.anki_values import AnkiValues
from app.module.logging_module import logger
from app.module.paths_module import TTS_OUTPUT_DIR
from app.service.speech.furigana_service import add_furigana
from app.util.exceptions import ServiceError


class DuplicateAnkiNoteError(Exception):
    def __init__(self, *, media_may_remain: bool = False):
        message = (
            "A matching Anki card already exists. You can update it in the exporter."
        )
        if media_may_remain:
            message += " An uploaded audio file may remain in Anki."
        super().__init__(message)


def create_card(req: AnkiCardRequest, values: AnkiValues) -> int:
    fields, audio_fields = _mapped_fields(req, values, generate_furigana=True)

    note = {
        "deckName": req.deck_name,
        "modelName": req.model_name,
        "fields": fields,
        "tags": ["tinkerm0nk3y808"],
    }

    stored_names = {}
    planned = {
        filename: _plan_audio(filename)
        for filename in dict.fromkeys(audio_fields.values())
    }
    if planned:
        _preflight_note(
            {
                **note,
                "fields": {
                    **fields,
                    **{
                        field: f"[sound:{planned[filename][1]}]"
                        for field, filename in audio_fields.items()
                    },
                },
            }
        )
        stored_names = {
            filename: _store_audio(*media) for filename, media in planned.items()
        }
        fields.update(_audio_references(audio_fields, stored_names))

    try:
        response = anki_gateway.post("addNote", {"note": note})
    except ServiceError as exc:
        if "duplicate" not in str(exc).casefold():
            raise
        media_may_remain = bool(stored_names)
        if (
            isinstance(exc, anki_gateway.AnkiConnectError)
            and exc.detail.casefold() == "cannot create note because it is a duplicate"
        ):
            media_may_remain = False
            for filename, stored_name in stored_names.items():
                if stored_name != planned[filename][1]:
                    media_may_remain = True
                    continue
                try:
                    anki_gateway.post("deleteMediaFile", {"filename": stored_name})
                except ServiceError as cleanup_error:
                    media_may_remain = True
                    logger.warning(
                        "Could not remove unreferenced Anki audio: %s", cleanup_error
                    )
        raise DuplicateAnkiNoteError(media_may_remain=media_may_remain) from exc
    if not response:
        raise ValueError("Failed to create card in Anki")

    # Try to open the card in Anki (using AnkiConnect's 'guiBrowse' action)
    note_id = response
    if note_id:
        try:
            # This will open the browser in Anki focused on the created note
            anki_gateway.post("guiEditNote", {"note": note_id})
        except ServiceError as e:
            logger.warning(f"Could not open card in Anki: {e}")

    return response


class AnkiNoteNotFoundError(Exception):
    pass


def update_card(req: AnkiCardRequest, note_id: int) -> dict[str, str]:
    deck_name = _deck_name(req.deck_id)
    if req.deck_name != deck_name:
        raise ValueError("The Anki deck does not match the selected configuration")
    records = _note_records([note_id])
    target = next((note for note in records if note.get("noteId") == note_id), None)
    if target is None or not _notes_in_deck([target], deck_name):
        raise AnkiNoteNotFoundError("That Anki note was not found in the selected deck")
    if target.get("modelName") != req.model_name:
        raise ValueError("The Anki note type does not match the selected configuration")

    fields, audio_fields = _mapped_fields(req, req.values or AnkiValues())
    if not fields and not audio_fields:
        raise ValueError("Provide at least one non-empty mapped field to update")
    if any(field not in target.get("fields", {}) for field in [*fields, *audio_fields]):
        raise ValueError("A mapped field does not exist on the selected Anki note")
    planned = {
        filename: _plan_audio(filename)
        for filename in dict.fromkeys(audio_fields.values())
    }
    stored_names = {
        filename: _store_audio(*media) for filename, media in planned.items()
    }
    fields.update(_audio_references(audio_fields, stored_names))

    anki_gateway.post("updateNoteFields", {"note": {"id": note_id, "fields": fields}})
    return fields


def find_notes(deck_id: int, query: str = "") -> list[dict]:
    deck_name = _deck_name(deck_id)
    search = _search_literal(f"deck:{deck_name}")
    if query.strip():
        search += " " + _search_literal(query.strip())
    note_ids = anki_gateway.post("findNotes", {"query": search})
    if not isinstance(note_ids, list):
        raise ServiceError("Invalid AnkiConnect note search response")
    notes = _notes_in_deck(_note_records(note_ids[:50]), deck_name) if note_ids else []
    return [
        {
            "note_id": note["noteId"],
            "model_name": note["modelName"],
            "fields": {field: data["value"] for field, data in note["fields"].items()},
        }
        for note in notes
    ]


def _search_literal(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _deck_name(deck_id: int) -> str:
    decks = anki_gateway.post("deckNamesAndIds")
    if not isinstance(decks, dict):
        raise ServiceError("Invalid AnkiConnect deck response")
    for name, identifier in decks.items():
        if identifier == deck_id:
            return name
    raise AnkiNoteNotFoundError("The selected Anki deck was not found")


def _note_records(note_ids: list[int]) -> list[dict]:
    notes = anki_gateway.post("notesInfo", {"notes": note_ids})
    if not isinstance(notes, list) or any(not isinstance(note, dict) for note in notes):
        raise ServiceError("Invalid AnkiConnect note details")
    return [note for note in notes if note]


def _notes_in_deck(notes: list[dict], deck_name: str) -> list[dict]:
    cards = [card_id for note in notes for card_id in note.get("cards", [])]
    if not cards:
        return []
    decks = anki_gateway.post("getDecks", {"cards": cards})
    if not isinstance(decks, dict):
        raise ServiceError("Invalid AnkiConnect card deck response")
    deck_cards = set(decks.get(deck_name, []))
    return [note for note in notes if deck_cards.intersection(note.get("cards", []))]


def _mapped_fields(
    req: AnkiCardRequest, values: AnkiValues, *, generate_furigana: bool = False
) -> tuple[dict[str, str], dict[str, str]]:
    available = values.to_dict()
    if (
        generate_furigana
        and values.sentence
        and values.sentence_furigana is None
        and "sentence_furigana" in req.settings.values()
    ):
        available["sentence_furigana"] = add_furigana(values.sentence)
    fields = {
        key: available[value]
        for key, value in req.settings.items()
        if isinstance(available.get(value), str) and available[value].strip()
    }
    recordings = {
        "sentence_audio": req.audio_filename,
        "audio": req.word_audio_filename,
    }
    audio_fields = {
        key: filename
        for key, value in req.settings.items()
        if (filename := recordings.get(value)) and key not in fields
    }
    return fields, audio_fields


def _audio_references(
    audio_fields: dict[str, str], stored_names: dict[str, str]
) -> dict[str, str]:
    return {
        field: f"[sound:{stored_names[filename]}]"
        for field, filename in audio_fields.items()
    }


def _plan_audio(filename: str) -> tuple[Path, str]:
    path = _audio_path(filename)
    return path, f"{path.stem}_{uuid4().hex}{path.suffix}"


def _preflight_note(note: dict) -> None:
    result = anki_gateway.post("canAddNotesWithErrorDetail", {"notes": [note]})
    if (
        not isinstance(result, list)
        or len(result) != 1
        or not isinstance(result[0], dict)
        or not isinstance(result[0].get("canAdd"), bool)
    ):
        raise ServiceError("Invalid response from AnkiConnect note preflight")
    if not result[0]["canAdd"]:
        detail = result[0].get("error") or "Anki rejected the note"
        if "duplicate" in str(detail).casefold():
            raise DuplicateAnkiNoteError
        raise ValueError(detail)


def _audio_path(filename: str) -> Path:
    output_dir = TTS_OUTPUT_DIR.resolve()
    path = output_dir / filename
    if path.resolve().parent != output_dir or path.is_symlink() or not path.is_file():
        raise FileNotFoundError("Generated Anki audio not found")
    return path


def _store_audio(path: Path, media_name: str) -> str:
    if anki_gateway.post("retrieveMediaFile", {"filename": media_name}) is not False:
        raise ServiceError("Could not confirm the generated Anki media name is unused")
    data = b64encode(path.read_bytes()).decode("ascii")
    stored_name = anki_gateway.post(
        "storeMediaFile",
        {"filename": media_name, "data": data, "deleteExisting": False},
    )
    if not stored_name:
        raise ValueError("Failed to store audio in Anki")
    return stored_name
