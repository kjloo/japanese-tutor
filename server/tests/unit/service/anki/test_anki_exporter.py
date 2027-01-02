import pytest

from app.gateway.anki.anki_card_request import AnkiCardRequest
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.model.anki.anki_values import AnkiValues
from app.service.anki.anki_exporter import AnkiExporter, DuplicateAnkiNoteError
from app.service.anki.directory_anki_media_resolver import DirectoryAnkiMediaResolver
from tests.fakes.fake_anki_gateway import FakeAnkiGateway


@pytest.fixture
def gateway():
    return FakeAnkiGateway(
        decks={"Study": 1, "Study::Subdeck": 2},
        models={"Basic": 3, "Other": 4},
        model_fields={"Basic": ["Front", "Back", "Clip"], "Other": ["Front"]},
    )


def test_creates_finds_and_updates_note_with_injected_gateway(tmp_path, gateway):
    exporter = AnkiExporter(gateway, DirectoryAnkiMediaResolver(tmp_path))
    req = AnkiCardRequest(
        1,
        "Study",
        "Basic",
        {"Front": "kanji", "Clip": "sentence_audio"},
        AnkiValues(kanji="猫"),
        audio_filename="cat.mp3",
        model_id=3,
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
        1, "Study", "Basic", {"Front": "kanji"}, AnkiValues(kanji="犬"), model_id=3
    )
    assert exporter.update_card(req, note_id) == {}
    assert all(call[0] != "update_note_fields" for call in gateway.calls)
    assert exporter.find_notes(1, "犬") == []
    assert exporter.find_notes(1, "猫")[0]["fields"]["Clip"] == f"[sound:{filename}]"


def test_preflight_duplicate_does_not_upload(tmp_path, gateway):
    exporter = AnkiExporter(gateway, DirectoryAnkiMediaResolver(tmp_path))
    req = AnkiCardRequest(
        1,
        "Study",
        "Basic",
        {"Front": "kanji", "Clip": "sentence_audio"},
        AnkiValues(kanji="猫"),
        audio_filename="cat.mp3",
        model_id=3,
    )
    (tmp_path / "cat.mp3").write_bytes(b"cat audio")
    exporter.create_card(req, req.values)
    [filename] = gateway.media
    with pytest.raises(DuplicateAnkiNoteError):
        exporter.create_card(req, req.values)
    assert gateway.media == {filename: b"cat audio"}
    assert gateway.calls[-1][0] == "can_add_note"


def test_search_pages_past_subdecks_and_other_note_types(gateway):
    for index in range(51):
        gateway.add_note(
            AnkiNoteDraft("Study::Subdeck", "Basic", {"Front": f"猫-{index}"}, [])
        )
        gateway.add_note(AnkiNoteDraft("Study", "Other", {"Front": f"猫-{index}"}, []))
    target = gateway.add_note(AnkiNoteDraft("Study", "Basic", {"Front": "猫"}, []))

    results = AnkiExporter(gateway).find_notes(1, "猫", model_id=3)

    assert [note["note_id"] for note in results] == [target]


def test_exact_reading_search_paginates_past_other_readings(gateway):
    for index in range(51):
        gateway.add_note(
            AnkiNoteDraft(
                "Study",
                "Basic",
                {"Front": str(index), "Word": "飲む", "Back": "いんむ"},
                [],
            )
        )
    target = gateway.add_note(
        AnkiNoteDraft("Study", "Basic", {"Front": "飲む", "Back": "のむ"}, [])
    )
    exporter = AnkiExporter(gateway)
    results = exporter.find_notes(1, "飲む", reading="のむ")
    assert [note["note_id"] for note in results] == [target]
    assert exporter.find_notes(1, "飲む", reading="よむ") == []
    with pytest.raises(ValueError, match="requires a word"):
        exporter.find_notes(1, reading="のむ")


@pytest.mark.parametrize("update", [False, True])
@pytest.mark.parametrize(
    ("deck_name", "model_id", "model_name", "field", "error"),
    [
        ("Old deck", 3, "Basic", "Front", "deck"),
        ("Study", 99, "Basic", "Front", "note type"),
        ("Study", 3, "Old type", "Front", "note type"),
        ("Study", 3, "Basic", "Renamed field", "Renamed field"),
    ],
)
def test_stale_destination_never_writes_media(
    gateway, tmp_path, update, deck_name, model_id, model_name, field, error
):
    target = gateway.add_note(
        AnkiNoteDraft("Study", "Basic", {"Front": "猫", "Clip": ""}, [])
    )
    exporter = AnkiExporter(gateway, DirectoryAnkiMediaResolver(tmp_path))
    (tmp_path / "cat.mp3").write_bytes(b"cat audio")
    req = AnkiCardRequest(
        1,
        deck_name,
        model_name,
        {field: "kanji", "Clip": "sentence_audio"},
        AnkiValues(kanji="犬"),
        audio_filename="cat.mp3",
        model_id=model_id,
    )

    with pytest.raises(ValueError, match=error):
        if update:
            exporter.update_card(req, target)
        else:
            exporter.create_card(req, req.values)

    assert not gateway.media
    assert gateway.notes[target].fields == {"Front": "猫", "Clip": ""}
    assert list(gateway.notes) == [target]


def test_update_skips_unchanged_and_blank_fields_and_rejects_missing_target_fields(
    gateway,
):
    target = gateway.add_note(
        AnkiNoteDraft("Study", "Basic", {"Front": "猫", "Back": "cat"}, [])
    )
    exporter = AnkiExporter(gateway)
    req = AnkiCardRequest(
        1,
        "Study",
        "Basic",
        {"Front": "kanji", "Back": "definition"},
        AnkiValues(kanji="猫", definition=" "),
        model_id=3,
    )
    assert exporter.update_card(req, target) == {}
    assert all(call[0] != "update_note_fields" for call in gateway.calls)
    req.settings["Clip"] = "sentence_audio"
    with pytest.raises(ValueError, match="Clip"):
        exporter.update_card(req, target)
