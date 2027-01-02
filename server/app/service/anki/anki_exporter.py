import re
from dataclasses import replace
from html import unescape
from pathlib import Path
from unicodedata import normalize
from uuid import uuid4

from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.gateway.anki.anki_duplicate_note_error import AnkiDuplicateNoteError
from app.gateway.anki.anki_gateway import AnkiGateway
from app.gateway.anki.anki_note import AnkiNote
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.model.anki.anki_values import AnkiValues
from app.module import gateway_module
from app.module.logging_module import logger
from app.service.anki.anki_collection import find_deck_name
from app.service.anki.anki_media_resolver import AnkiMediaResolver
from app.service.anki.anki_note_not_found_error import AnkiNoteNotFoundError
from app.service.anki.directory_anki_media_resolver import default_media_resolver
from app.service.anki.duplicate_anki_note_error import DuplicateAnkiNoteError
from app.service.speech.furigana_service import KANJI, KATAKANA, add_furigana
from app.util.exceptions import ServiceError

_ANKI_HTML_TAG = re.compile(r"<[^>]+>")
_BRACKETED_READING = r"\[([ぁ-ゖゝゞァ-ヺヽヾー]+)\]"
_WHOLE_WORD_FURIGANA = re.compile(rf"(.+){_BRACKETED_READING}")
_FURIGANA_SPAN = re.compile(rf"\s*({KANJI.pattern}){_BRACKETED_READING}")


def _matches_word_reading(note: AnkiNote, word: str, reading: str) -> bool:
    fields = {
        normalize("NFKC", unescape(_ANKI_HTML_TAG.sub("", field))).strip()
        for field in note.fields.values()
    }
    annotated = set()
    for value in fields:
        whole_word = _WHOLE_WORD_FURIGANA.fullmatch(value)
        if whole_word and whole_word[1] == word:
            annotated.add(whole_word[2].translate(KATAKANA))
        elif value != word and _FURIGANA_SPAN.sub(r"\1", value) == word:
            annotated.add(_FURIGANA_SPAN.sub(r"\2", value).translate(KATAKANA))
    if annotated:
        return reading in annotated
    return word in fields and any(
        field.translate(KATAKANA) == reading for field in fields
    )


class AnkiExporter:
    def __init__(
        self,
        gateway: AnkiGateway | None = None,
        media_resolver: AnkiMediaResolver | None = None,
    ):
        self._gateway = gateway
        self._media_resolver = media_resolver

    @property
    def gateway(self) -> AnkiGateway:
        return (
            self._gateway if self._gateway is not None else gateway_module.anki_gateway
        )

    def create_card(self, req: AnkiCardRequest, values: AnkiValues) -> int:
        fields, audio_fields = _mapped_fields(req, values, generate_furigana=True)
        if not fields and not audio_fields:
            raise ValueError("Provide at least one non-empty mapped field to create")
        deck_name, model_name = self._validate_destination(req)

        draft = AnkiNoteDraft(deck_name, model_name, fields, ["tinkerm0nk3y808"])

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
        deck_name, model_name = self._validate_destination(req)
        records = self.gateway.get_notes_info([note_id])
        target = next((note for note in records if note.note_id == note_id), None)
        if target is None or not self._notes_in_deck([target], deck_name):
            raise AnkiNoteNotFoundError(
                "That Anki note was not found in the selected deck"
            )
        if target.model_name != model_name:
            raise ValueError(
                "The Anki note type does not match the selected configuration"
            )

        fields, audio_fields = _mapped_fields(req, req.values or AnkiValues())
        if not fields and not audio_fields:
            raise ValueError("Provide at least one non-empty mapped field to update")
        self._validate_fields(req, set(target.fields), "selected Anki note")
        fields = {
            name: value
            for name, value in fields.items()
            if target.fields[name] != value
            and not (req.settings[name] == "kanji" and target.fields[name].strip())
        }
        stored_names = self._upload_audio(self._plan_audio(audio_fields))
        fields.update(_audio_references(audio_fields, stored_names))
        if fields:
            self.gateway.update_note_fields(note_id, fields)
        return fields

    def find_notes(
        self,
        deck_id: int,
        query: str = "",
        model_id: int | None = None,
        reading: str = "",
    ) -> list[dict]:
        word = normalize("NFKC", query.strip())
        reading = normalize("NFKC", reading.strip()).translate(KATAKANA)
        if reading and not word:
            raise ValueError("An exact reading requires a word")
        deck_name = self._deck_name(deck_id)
        model_name = self._model_name(model_id) if model_id is not None else None
        note_ids = self.gateway.find_notes(deck_name, query)
        limit = 50
        notes = []
        for start in range(0, len(note_ids), limit):
            batch = self.gateway.get_notes_info(note_ids[start : start + limit])
            notes.extend(
                self._notes_in_deck(
                    [
                        note
                        for note in batch
                        if (model_name is None or note.model_name == model_name)
                        and (not reading or _matches_word_reading(note, word, reading))
                    ],
                    deck_name,
                )
            )
            if len(notes) >= limit:
                break
        return [
            {
                "note_id": note.note_id,
                "model_name": note.model_name,
                "fields": note.fields,
            }
            for note in notes[:limit]
        ]

    def _validate_destination(self, req: AnkiCardRequest) -> tuple[str, str]:
        deck_name = find_deck_name(self.gateway.get_decks(), req.deck_id)
        if deck_name is None or req.deck_name != deck_name:
            raise ValueError("The Anki deck does not match the selected configuration")
        model_name = self._model_name(req.model_id)
        if req.model_name != model_name:
            raise ValueError(
                "The Anki note type does not match the selected configuration"
            )
        self._validate_fields(
            req,
            set(self.gateway.get_model_fields(model_name)),
            "selected Anki note type",
        )
        return deck_name, model_name

    @staticmethod
    def _validate_fields(
        req: AnkiCardRequest, existing_fields: set[str], destination: str
    ):
        missing = sorted(req.settings.keys() - existing_fields)
        if missing:
            raise ValueError(
                f"Mapped fields not found on the {destination}: {', '.join(missing)}"
            )

    def _model_name(self, model_id: int) -> str:
        for model in self.gateway.find_models_by_ids([model_id]):
            if model.model_id == model_id:
                return model.name
        raise ValueError("The selected Anki note type was not found")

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

    def _plan_audio(self, audio_fields: dict[str, str]) -> dict[str, tuple[bytes, str]]:
        return {
            filename: self._plan_recording(filename)
            for filename in dict.fromkeys(audio_fields.values())
        }

    def _plan_recording(self, reference: str) -> tuple[bytes, str]:
        resolver = self._media_resolver or default_media_resolver
        filename, data = resolver.resolve(reference)
        name = Path(filename)
        return data, f"{name.stem}_{uuid4().hex}{name.suffix}"

    def _upload_audio(self, planned: dict[str, tuple[bytes, str]]) -> dict[str, str]:
        stored_names = {}
        for filename, (data, media_name) in planned.items():
            if self.gateway.media_exists(media_name):
                raise ServiceError(
                    "Could not confirm the generated Anki media name is unused"
                )
            stored_names[filename] = self.gateway.store_media_file(media_name, data)
        return stored_names

    def _cleanup_duplicate_audio(
        self, planned: dict[str, tuple[bytes, str]], stored_names: dict[str, str]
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
        key: (
            available[value]
            .replace("\r\n", "\n")
            .replace("\r", "\n")
            .replace("\n", "<br>")
            if value == "definition"
            else available[value]
        )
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


def update_card(req: AnkiCardRequest, note_id: int) -> dict[str, str]:
    return _default_exporter.update_card(req, note_id)


def find_notes(
    deck_id: int, query: str = "", model_id: int | None = None, reading: str = ""
) -> list[dict]:
    return _default_exporter.find_notes(deck_id, query, model_id, reading)
