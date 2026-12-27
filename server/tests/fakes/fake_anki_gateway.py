from copy import deepcopy
from itertools import count

from app.gateway.anki.anki_duplicate_note_error import AnkiDuplicateNoteError
from app.gateway.anki.anki_gateway import AnkiGateway
from app.gateway.anki.anki_model import AnkiModel
from app.gateway.anki.anki_note import AnkiNote
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.gateway.anki.anki_note_preflight import AnkiNotePreflight
from app.util.exceptions import ServiceError


class FakeAnkiGateway(AnkiGateway):
    def __init__(self, *, decks=None, models=None, model_fields=None):
        self.decks = dict(decks or {})
        self.models = dict(models or {})
        self.model_fields = deepcopy(model_fields or {})
        self.notes: dict[int, AnkiNote] = {}
        self.cards: dict[int, tuple[int, str]] = {}
        self.media: dict[str, bytes] = {}
        self.calls: list[tuple] = []
        self._note_ids = count(123)

    def get_decks(self) -> dict[str, int]:
        self.calls.append(("get_decks",))
        return self.decks.copy()

    def get_models(self) -> dict[str, int]:
        self.calls.append(("get_models",))
        return self.models.copy()

    def find_models_by_ids(self, model_ids: list[int]) -> list[AnkiModel]:
        self.calls.append(("find_models_by_ids", model_ids.copy()))
        return [
            AnkiModel(ident, name)
            for name, ident in self.models.items()
            if ident in model_ids
        ]

    def get_model_fields(self, model_name: str) -> list[str]:
        self.calls.append(("get_model_fields", model_name))
        return self.model_fields.get(model_name, []).copy()

    def find_cards(self, deck_name: str) -> list[int]:
        self.calls.append(("find_cards", deck_name))
        return self._cards_in(deck_name)

    def cards_to_notes(self, card_ids: list[int]) -> list[int]:
        self.calls.append(("cards_to_notes", card_ids.copy()))
        return list(
            dict.fromkeys(
                self.cards[card][0] for card in card_ids if card in self.cards
            )
        )

    def find_notes(self, deck_name: str, query: str = "") -> list[int]:
        self.calls.append(("find_notes", deck_name, query))
        needle = query.strip().casefold()
        note_ids = dict.fromkeys(
            self.cards[card][0] for card in self._cards_in(deck_name)
        )
        return [
            ident
            for ident in note_ids
            if not needle
            or any(
                needle in value.casefold()
                for value in self.notes[ident].fields.values()
            )
        ]

    def get_notes_info(self, note_ids: list[int]) -> list[AnkiNote]:
        self.calls.append(("get_notes_info", note_ids.copy()))
        return [
            deepcopy(self.notes[ident]) for ident in note_ids if ident in self.notes
        ]

    def get_card_decks(self, card_ids: list[int]) -> dict[str, list[int]]:
        self.calls.append(("get_card_decks", card_ids.copy()))
        decks: dict[str, list[int]] = {}
        for card in card_ids:
            if card in self.cards:
                decks.setdefault(self.cards[card][1], []).append(card)
        return decks

    def can_add_note(self, draft: AnkiNoteDraft) -> AnkiNotePreflight:
        self.calls.append(("can_add_note", deepcopy(draft)))
        if self._is_duplicate(draft):
            raise AnkiDuplicateNoteError("Duplicate note")
        return AnkiNotePreflight(True)

    def add_note(self, draft: AnkiNoteDraft) -> int:
        self.calls.append(("add_note", deepcopy(draft)))
        if self._is_duplicate(draft):
            raise AnkiDuplicateNoteError("Duplicate note", confirmed=True)
        note_id = next(self._note_ids)
        card_id = note_id
        self.cards[card_id] = (note_id, draft.deck_name)
        self.notes[note_id] = AnkiNote(
            note_id, draft.model_name, draft.fields.copy(), [card_id]
        )
        return note_id

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        self.calls.append(("update_note_fields", note_id, fields.copy()))
        self.notes[note_id].fields.update(fields)

    def media_exists(self, filename: str) -> bool:
        self.calls.append(("media_exists", filename))
        return filename in self.media

    def store_media_file(self, filename: str, data: bytes) -> str:
        self.calls.append(("store_media_file", filename, data))
        if filename in self.media:
            raise ServiceError("Media already exists")
        self.media[filename] = data
        return filename

    def delete_media_file(self, filename: str) -> None:
        self.calls.append(("delete_media_file", filename))
        self.media.pop(filename, None)

    def open_note_in_gui(self, note_id: int) -> None:
        self.calls.append(("open_note_in_gui", note_id))

    def _cards_in(self, deck_name: str) -> list[int]:
        return [
            card
            for card, (_, deck) in self.cards.items()
            if deck == deck_name or deck.startswith(f"{deck_name}::")
        ]

    def _is_duplicate(self, draft: AnkiNoteDraft) -> bool:
        model_name = draft.model_name
        field = next(iter(self.model_fields.get(model_name) or draft.fields), None)
        value = draft.fields.get(field) if field is not None else None
        return bool(value) and any(
            saved.model_name == model_name and saved.fields.get(field) == value
            for saved in self.notes.values()
        )
