import pytest

from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.gateway.anki.anki_model import AnkiModel
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.model.anki.anki_values import AnkiValues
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


def test_reads_fields_only_for_the_requested_model(monkeypatch):
    gateway = FakeAnkiGateway(
        model_fields={"Other": ["Wrong"], "Basic": ["Front", "Back"]}
    )
    models = [AnkiModel(1, "Other"), AnkiModel(2, "Basic")]
    monkeypatch.setattr(gateway, "find_models_by_ids", lambda _: models)
    service = AnkiService(gateway)

    assert service.get_model_fields(2) == ["Front", "Back"]
    with pytest.raises(ValueError, match="No models found"):
        service.get_model_fields(3)
    assert gateway.calls == [("get_model_fields", "Basic")]


def test_searches_and_updates_with_the_injected_gateway():
    gateway = FakeAnkiGateway(
        decks={"Study": 1}, models={"Basic": 2}, model_fields={"Basic": ["Front"]}
    )
    service = AnkiService(gateway)
    assert service.find_notes(1, model_id=2) == []

    note_id = gateway.add_note(AnkiNoteDraft("Study", "Basic", {"Front": "猫"}, []))
    assert service.find_notes(1, "猫", 2) == [
        {"note_id": note_id, "model_name": "Basic", "fields": {"Front": "猫"}}
    ]
    request = AnkiCardRequest(
        1,
        "Study",
        "Basic",
        {"Front": "kanji"},
        model_id=2,
        values=AnkiValues(kanji="犬"),
    )
    assert service.update_card(request, note_id) == {"Front": "犬"}
    assert gateway.notes[note_id].fields == {"Front": "犬"}
