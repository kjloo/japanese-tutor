import pytest

from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.service.anki.anki_service import AnkiService
from tests.fakes.fake_anki_gateway import FakeAnkiGateway


def test_reads_decks_models_and_card_fields():
    gateway = FakeAnkiGateway(
        decks={"Study": 1},
        models={"Basic": 2},
        model_fields={"Basic": ["Front", "Back"]},
    )
    gateway.add_note(AnkiNoteDraft("Study", "Basic", {"Front": "猫"}, []))
    gateway.add_note(AnkiNoteDraft("Study", "Basic", {"Back": "cat"}, []))
    service = AnkiService(gateway)
    assert service.get_deck_names() == {"Study": 1}
    assert service.get_deck_name_by_id(1) == "Study"
    assert service.get_model_names() == {"Basic": 2}
    assert service.get_model_fields(2) == ["Front", "Back"]
    assert service.get_cards_in_deck(1, "Front") == ["猫"]


def test_reports_empty_and_unknown_collections():
    service = AnkiService(FakeAnkiGateway(decks={"Study": 1}))
    with pytest.raises(ValueError, match="Deck 2 not found"):
        service.get_notes_in_deck(2)
    with pytest.raises(ValueError, match="No cards found"):
        service.get_notes_in_deck(1)
    with pytest.raises(ValueError, match="No models found"):
        service.get_model_fields(2)
    with pytest.raises(ValueError, match="No decks found"):
        AnkiService(FakeAnkiGateway()).get_deck_names()
