import pytest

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
    gateway = FakeAnkiGateway(
        decks={"Deck": 1},
        models={"Basic": 2},
        model_fields={"Basic": ["Front", "Example"]},
    )
    request = AnkiCardRequest(
        1,
        "Deck",
        "Basic",
        {"Front": "kanji", "Example": "sentence"},
        values,
        model_id=2,
    )

    assert AnkiService(gateway).create_card_in_deck(request) == 123
    [draft] = [call[1] for call in gateway.calls if call[0] == "add_note"]
    assert draft.fields == {
        "Front": "猫",
        "Example": "猫が寝る。",
    }


@pytest.mark.parametrize("values", [{}, {"kanji": " "}, None])
def test_anki_endpoint_rejects_empty_values_without_writing(
    client, monkeypatch, values
):
    gateway = FakeAnkiGateway()
    monkeypatch.setattr(gateway_module, "anki_gateway", gateway)

    response = client.post(
        "/api/anki/decks/1/cards",
        json={
            "deck_name": "Deck",
            "model_id": 2,
            "model_name": "Basic",
            "settings": {"Front": "kanji", "Back": "definition", "Audio": "audio"},
            **({"values": values} if values is not None else {}),
        },
    )

    assert response.status_code == 400
    assert "non-empty mapped field" in response.json()["error"]
    assert not gateway.notes
    assert not gateway.media
