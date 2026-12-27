from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.model.anki.anki_values import AnkiValues
from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent
from app.model.short_def import ShortDef
from app.module import gateway_module
from app.service.anki.anki_service import AnkiService
from tests.fakes.fake_anki_gateway import FakeAnkiGateway


def test_word_entry_can_supply_anki_fields():
    first = JapaneseContent("猫がいる。")
    selected = JapaneseContent("猫が寝る。")
    definition = ShortDef("cat", "猫", "ねこ", "neko")
    entry = WordEntry("猫", definition, [first, selected])

    values = AnkiValues.from_word_entry(entry, selected)

    assert values.to_dict() == {
        "kanji": "猫",
        "definition": "cat",
        "hiragana": "ねこ",
        "romaji": "neko",
        "sentence": "猫が寝る。",
    }
    assert AnkiValues.from_word_entry(WordEntry("猫")).to_dict() == {"kanji": "猫"}
    gateway = FakeAnkiGateway()
    request = AnkiCardRequest(
        1, "Deck", "Basic", {"Front": "kanji", "Example": "sentence"}, values
    )

    assert AnkiService(gateway).create_card_in_deck(request) == 123
    assert gateway.calls[0][1].fields == {
        "Front": "猫",
        "Example": "猫が寝る。",
    }


def test_anki_endpoint_preserves_default_note_fields(client, monkeypatch):
    gateway = FakeAnkiGateway()
    monkeypatch.setattr(gateway_module, "anki_gateway", gateway)

    response = client.post(
        "/api/anki/decks/1/cards",
        json={
            "deck_name": "Deck",
            "model_name": "Basic",
            "settings": {"Front": "kanji", "Back": "definition", "Audio": "audio"},
        },
    )

    assert response.json() == {"note": 123}
    assert gateway.calls[0][1].fields == {
        "Front": "飲む",
        "Back": "to drink",
    }
