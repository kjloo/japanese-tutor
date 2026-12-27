import pytest

from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.model.anki.anki_values import AnkiValues
from app.service.anki.anki_exporter import AnkiExporter, DuplicateAnkiNoteError
from tests.fakes.fake_anki_gateway import FakeAnkiGateway


def test_creates_finds_and_updates_note_with_injected_gateway(tmp_path):
    gateway = FakeAnkiGateway(decks={"Study": 1})
    exporter = AnkiExporter(gateway, tmp_path)
    req = AnkiCardRequest(
        1,
        "Study",
        "Basic",
        {"Front": "kanji", "Clip": "sentence_audio"},
        AnkiValues(kanji="猫"),
        audio_filename="cat.mp3",
    )
    (tmp_path / "cat.mp3").write_bytes(b"cat audio")
    assert exporter.find_notes(1) == []
    note_id = exporter.create_card(req, req.values)
    [filename] = gateway.media
    assert gateway.media[filename] == b"cat audio"
    assert exporter.find_notes(1, "猫") == [
        {
            "note_id": note_id,
            "model_name": "Basic",
            "fields": {"Front": "猫", "Clip": f"[sound:{filename}]"},
        }
    ]
    req = AnkiCardRequest(
        1, "Study", "Basic", {"Front": "kanji"}, AnkiValues(kanji="犬")
    )
    assert exporter.update_card(req, note_id) == {"Front": "犬"}
    assert exporter.find_notes(1, "猫") == []
    assert exporter.find_notes(1, "犬")[0]["fields"]["Clip"] == f"[sound:{filename}]"


def test_preflight_duplicate_does_not_upload(tmp_path):
    gateway = FakeAnkiGateway(decks={"Study": 1})
    exporter = AnkiExporter(gateway, tmp_path)
    req = AnkiCardRequest(
        1,
        "Study",
        "Basic",
        {"Front": "kanji", "Clip": "sentence_audio"},
        AnkiValues(kanji="猫"),
        audio_filename="cat.mp3",
    )
    (tmp_path / "cat.mp3").write_bytes(b"cat audio")
    exporter.create_card(req, req.values)
    [filename] = gateway.media
    with pytest.raises(DuplicateAnkiNoteError):
        exporter.create_card(req, req.values)
    assert gateway.media == {filename: b"cat audio"}
    assert gateway.calls[-1][0] == "can_add_note"
