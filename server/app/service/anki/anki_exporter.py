from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.gateway.anki.anki_duplicate_note_error import AnkiDuplicateNoteError
from app.gateway.anki.anki_gateway import AnkiGateway
from app.gateway.anki.anki_note import AnkiNote
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.model.anki.anki_values import AnkiValues
from app.module import gateway_module
from app.module.logging_module import logger
from app.module.paths_module import TTS_OUTPUT_DIR
from app.service.anki.anki_collection import find_deck_name
from app.service.anki.anki_note_not_found_error import AnkiNoteNotFoundError
from app.service.anki.duplicate_anki_note_error import DuplicateAnkiNoteError
from app.service.speech.furigana_service import add_furigana
from app.util.exceptions import ServiceError


class AnkiExporter:
    def __init__(
        self, gateway: AnkiGateway | None = None, media_dir: Path | None = None
    ):
        self._gateway = gateway
        self._media_dir = media_dir

    @property
    def gateway(self) -> AnkiGateway:
        return (
            self._gateway if self._gateway is not None else gateway_module.anki_gateway
        )

    def create_card(self, req: AnkiCardRequest, values: AnkiValues) -> int:
        fields, audio_fields = _mapped_fields(req, values, generate_furigana=True)

        draft = AnkiNoteDraft(
            req.deck_name, req.model_name, fields, ["tinkerm0nk3y808"]
        )

        planned = self._plan_audio(audio_fields)
        if planned:
            preview_names = {filename: name for filename, (_, name) in planned.items()}
            self._preflight_note(
                replace(
                    draft,
                    fields={
                        **fields,
                        **_audio_references(audio_fields, preview_names),
                    },
                )
            )
        stored_names = self._upload_audio(planned)
        draft = replace(
            draft, fields={**fields, **_audio_references(audio_fields, stored_names)}
        )

        try:
            note_id = self.gateway.add_note(draft)
        except AnkiDuplicateNoteError as exc:
            media_may_remain = bool(stored_names)
            if exc.confirmed:
                media_may_remain = self._cleanup_duplicate_audio(planned, stored_names)
            raise DuplicateAnkiNoteError(media_may_remain=media_may_remain) from exc

        try:
            self.gateway.open_note_in_gui(note_id)
        except ServiceError as exc:
            logger.warning("Could not open card in Anki: %s", exc)
        return note_id

    def update_card(self, req: AnkiCardRequest, note_id: int) -> dict[str, str]:
        deck_name = self._deck_name(req.deck_id)
        if req.deck_name != deck_name:
            raise ValueError("The Anki deck does not match the selected configuration")
        records = self.gateway.get_notes_info([note_id])
        target = next((note for note in records if note.note_id == note_id), None)
        if target is None or not self._notes_in_deck([target], deck_name):
            raise AnkiNoteNotFoundError(
                "That Anki note was not found in the selected deck"
            )
        if target.model_name != req.model_name:
            raise ValueError(
                "The Anki note type does not match the selected configuration"
            )

        fields, audio_fields = _mapped_fields(req, req.values or AnkiValues())
        if not fields and not audio_fields:
            raise ValueError("Provide at least one non-empty mapped field to update")
        if any(field not in target.fields for field in [*fields, *audio_fields]):
            raise ValueError("A mapped field does not exist on the selected Anki note")
        stored_names = self._upload_audio(self._plan_audio(audio_fields))
        fields.update(_audio_references(audio_fields, stored_names))
        self.gateway.update_note_fields(note_id, fields)
        return fields

    def find_notes(self, deck_id: int, query: str = "") -> list[dict]:
        deck_name = self._deck_name(deck_id)
        note_ids = self.gateway.find_notes(deck_name, query)
        notes = (
            self._notes_in_deck(self.gateway.get_notes_info(note_ids[:50]), deck_name)
            if note_ids
            else []
        )
        return [
            {
                "note_id": note.note_id,
                "model_name": note.model_name,
                "fields": note.fields,
            }
            for note in notes
        ]

    def _deck_name(self, deck_id: int) -> str:
        name = find_deck_name(self.gateway.get_decks(), deck_id)
        if name is None:
            raise AnkiNoteNotFoundError("The selected Anki deck was not found")
        return name

    def _notes_in_deck(self, notes: list[AnkiNote], deck_name: str) -> list[AnkiNote]:
        cards = [card_id for note in notes for card_id in note.card_ids]
        if not cards:
            return []
        deck_cards = set(self.gateway.get_card_decks(cards).get(deck_name, []))
        return [note for note in notes if deck_cards.intersection(note.card_ids)]

    def _preflight_note(self, draft: AnkiNoteDraft) -> None:
        try:
            preflight = self.gateway.can_add_note(draft)
        except AnkiDuplicateNoteError as exc:
            raise DuplicateAnkiNoteError from exc
        if not preflight.can_add:
            raise ValueError(preflight.error or "Anki rejected the note")

    def _plan_audio(self, audio_fields: dict[str, str]) -> dict[str, tuple[Path, str]]:
        return {
            filename: self._plan_recording(filename)
            for filename in dict.fromkeys(audio_fields.values())
        }

    def _plan_recording(self, filename: str) -> tuple[Path, str]:
        output_dir = (self._media_dir or TTS_OUTPUT_DIR).resolve()
        path = output_dir / filename
        if (
            path.resolve().parent != output_dir
            or path.is_symlink()
            or not path.is_file()
        ):
            raise FileNotFoundError("Generated Anki audio not found")
        return path, f"{path.stem}_{uuid4().hex}{path.suffix}"

    def _upload_audio(self, planned: dict[str, tuple[Path, str]]) -> dict[str, str]:
        stored_names = {}
        for filename, (path, media_name) in planned.items():
            if self.gateway.media_exists(media_name):
                raise ServiceError(
                    "Could not confirm the generated Anki media name is unused"
                )
            stored_names[filename] = self.gateway.store_media_file(
                media_name, path.read_bytes()
            )
        return stored_names

    def _cleanup_duplicate_audio(
        self, planned: dict[str, tuple[Path, str]], stored_names: dict[str, str]
    ) -> bool:
        media_may_remain = False
        for filename, stored_name in stored_names.items():
            if stored_name != planned[filename][1]:
                media_may_remain = True
                continue
            try:
                self.gateway.delete_media_file(stored_name)
            except ServiceError as cleanup_error:
                media_may_remain = True
                logger.warning(
                    "Could not remove unreferenced Anki audio: %s", cleanup_error
                )
        return media_may_remain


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


_default_exporter = AnkiExporter()


def create_card(req: AnkiCardRequest, values: AnkiValues) -> int:
    return _default_exporter.create_card(req, values)


def update_card(req: AnkiCardRequest, note_id: int) -> dict[str, str]:
    return _default_exporter.update_card(req, note_id)


def find_notes(deck_id: int, query: str = "") -> list[dict]:
    return _default_exporter.find_notes(deck_id, query)
