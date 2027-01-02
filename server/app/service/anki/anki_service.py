from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.gateway.anki.anki_gateway import AnkiGateway
from app.gateway.anki.anki_note import AnkiNote
from app.model.anki.anki_values import AnkiValues
from app.module import gateway_module
from app.module.logging_module import logger
from app.service.anki.anki_collection import find_deck_name
from app.service.anki.anki_exporter import AnkiExporter


class AnkiService:
    def __init__(self, gateway: AnkiGateway | None = None):
        self._gateway = gateway
        self._exporter = AnkiExporter(gateway)

    @property
    def gateway(self) -> AnkiGateway:
        return (
            self._gateway if self._gateway is not None else gateway_module.anki_gateway
        )

    def create_card_in_deck(self, card: AnkiCardRequest) -> int:
        return self._exporter.create_card(card, card.values or AnkiValues())

    def find_notes(
        self,
        deck_id: int,
        query: str = "",
        model_id: int | None = None,
        reading: str = "",
    ) -> list[dict]:
        return self._exporter.find_notes(deck_id, query, model_id, reading)

    def update_card(self, card: AnkiCardRequest, note_id: int) -> dict[str, str]:
        return self._exporter.update_card(card, note_id)

    def get_deck_names(self) -> dict[str, int]:
        decks = self.gateway.get_decks()
        if not decks:
            raise ValueError("No decks found")
        return decks

    def get_deck_name_by_id(self, deck_id: int) -> str:
        if not isinstance(deck_id, int):
            raise TypeError("Deck ID must be an integer")
        deck_name = find_deck_name(self.get_deck_names(), deck_id)
        if deck_name is None:
            raise ValueError(f"Deck {deck_id} not found")
        return deck_name

    def get_model_names(self) -> dict[str, int]:
        models = self.gateway.get_models()
        if not models:
            raise ValueError("No models found")
        return models

    def get_model_fields(self, model_id: int) -> list[str]:
        models = self.gateway.find_models_by_ids([model_id])
        model = next((model for model in models if model.model_id == model_id), None)
        if model is None:
            raise ValueError(f"No models found for IDs: {[model_id]}")
        model_name = model.name
        fields = self.gateway.get_model_fields(model_name)
        if not fields:
            raise ValueError(f"No fields found for model '{model_name}'")
        return fields

    def get_cards_in_deck(self, deck_id: int, field_name: str) -> list[str]:
        field_values = []
        for note in self.get_notes_in_deck(deck_id):
            if field_name in note.fields:
                field_values.append(note.fields[field_name])
            else:
                logger.warning(
                    "Field '%s' not found in note: %s", field_name, note.note_id
                )
        return field_values

    def get_notes_in_deck(self, deck_id: int) -> list[AnkiNote]:
        deck_name = self.get_deck_name_by_id(deck_id)
        card_ids = self.gateway.find_cards(deck_name)
        if not card_ids:
            raise ValueError(f"No cards found in deck '{deck_name}'")
        note_ids = self.gateway.cards_to_notes(card_ids)
        if not note_ids:
            raise ValueError("No notes found for the given cards")
        notes = self.gateway.get_notes_info(note_ids)
        if not notes:
            raise ValueError("No note data found for the given notes")
        return notes


_default_service = AnkiService()


def create_card_in_deck(card: AnkiCardRequest) -> int:
    return _default_service.create_card_in_deck(card)


def find_notes(
    deck_id: int, query: str = "", model_id: int | None = None, reading: str = ""
) -> list[dict]:
    return _default_service.find_notes(deck_id, query, model_id, reading)


def update_card(card: AnkiCardRequest, note_id: int) -> dict[str, str]:
    return _default_service.update_card(card, note_id)


def get_deck_names() -> dict[str, int]:
    return _default_service.get_deck_names()


def get_model_names() -> dict[str, int]:
    return _default_service.get_model_names()


def get_model_fields(model_id: int) -> list[str]:
    return _default_service.get_model_fields(model_id)


def get_cards_in_deck(deck_id: int, field_name: str) -> list[str]:
    return _default_service.get_cards_in_deck(deck_id, field_name)
