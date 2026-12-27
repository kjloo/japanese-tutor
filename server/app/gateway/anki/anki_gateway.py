from abc import ABC, abstractmethod

from app.gateway.anki.anki_model import AnkiModel
from app.gateway.anki.anki_note import AnkiNote
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.gateway.anki.anki_note_preflight import AnkiNotePreflight


class AnkiGateway(ABC):
    """Anki collection, media and GUI operations.

    Missing notes are omitted. Searches take literal text, not a provider
    search expression.
    """

    @abstractmethod
    def get_decks(self) -> dict[str, int]:
        pass

    @abstractmethod
    def get_models(self) -> dict[str, int]:
        pass

    @abstractmethod
    def find_models_by_ids(self, model_ids: list[int]) -> list[AnkiModel]:
        pass

    @abstractmethod
    def get_model_fields(self, model_name: str) -> list[str]:
        pass

    @abstractmethod
    def find_cards(self, deck_name: str) -> list[int]:
        pass

    @abstractmethod
    def cards_to_notes(self, card_ids: list[int]) -> list[int]:
        pass

    @abstractmethod
    def find_notes(self, deck_name: str, query: str = "") -> list[int]:
        pass

    @abstractmethod
    def get_notes_info(self, note_ids: list[int]) -> list[AnkiNote]:
        pass

    @abstractmethod
    def get_card_decks(self, card_ids: list[int]) -> dict[str, list[int]]:
        pass

    @abstractmethod
    def can_add_note(self, draft: AnkiNoteDraft) -> AnkiNotePreflight:
        """Return a preflight result or raise AnkiDuplicateNoteError."""

    @abstractmethod
    def add_note(self, draft: AnkiNoteDraft) -> int:
        """Return the new note ID or raise; indicate duplicates with AnkiDuplicateNoteError."""

    @abstractmethod
    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        pass

    @abstractmethod
    def media_exists(self, filename: str) -> bool:
        pass

    @abstractmethod
    def store_media_file(self, filename: str, data: bytes) -> str:
        """Store without replacing existing media and return the actual stored name."""

    @abstractmethod
    def delete_media_file(self, filename: str) -> None:
        pass

    @abstractmethod
    def open_note_in_gui(self, note_id: int) -> None:
        pass
