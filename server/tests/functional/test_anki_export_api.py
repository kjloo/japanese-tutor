import re
from unittest.mock import Mock

import pytest
from requests import Timeout

from app.gateway.anki.anki_connect_gateway import AnkiConnectGateway
from app.gateway.anki.anki_model import AnkiModel
from app.model.anki.anki_settings import AnkiSettings
from app.model.anki.anki_values import AnkiValues
from app.model.frequency.word_entry import WordEntry
from app.module import gateway_module
from app.module.dictionary_module import dictionary
from app.service.anki import anki_exporter, anki_prepare_service, anki_settings_service
from app.service.anki.directory_anki_media_resolver import DirectoryAnkiMediaResolver
from app.util.exceptions import ServiceError
from tests.fakes.fake_anki_gateway import FakeAnkiGateway
from tests.fakes.fake_anki_repository import FakeAnkiRepository

CAN_ADD = [{"canAdd": True, "error": None}]
MODEL_FIELDS = [
    "Expression",
    "Reading",
    "Natural Sentence Audio",
    "Natural Audio",
    "Gloss",
    "Front",
]


@pytest.fixture(autouse=True)
def export_destination(monkeypatch, tmp_path):
    monkeypatch.setattr(
        anki_exporter, "default_media_resolver", DirectoryAnkiMediaResolver(tmp_path)
    )
    monkeypatch.setattr(
        gateway_module.anki_gateway,
        "find_models_by_ids",
        lambda ids: [AnkiModel(7, "Custom")] if 7 in ids else [],
    )
    monkeypatch.setattr(
        gateway_module.anki_gateway, "get_model_fields", lambda _: MODEL_FIELDS
    )


@pytest.fixture
def create_transport(monkeypatch):
    monkeypatch.setattr(
        gateway_module.anki_gateway, "get_decks", lambda: {"Japanese": 1}
    )


def card_payload(**kwargs):
    return {
        "deck_name": "Japanese",
        "model_id": 7,
        "model_name": "Custom",
        "settings": {
            "Expression": "sentence",
            "Reading": "sentence_furigana",
            "Natural Sentence Audio": "sentence_audio",
            "Natural Audio": "audio",
            "Gloss": "translation",
        },
        **kwargs,
    }


@pytest.mark.usefixtures("create_transport")
def test_word_check_exports_unique_fields_and_preserves_distinct_readings(
    client, monkeypatch
):
    post = Mock(side_effect=[123, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    prompt = WordEntry("図書", dictionary.short_lookup("図書")).to_word_check_dict()

    response = client.post(
        "/api/anki/decks/1/cards",
        json=card_payload(
            values=prompt["definition"],
            settings={"Front": "kanji", "Gloss": "definition", "Reading": "hiragana"},
        ),
    )

    assert response.json() == {"note": 123}
    assert post.call_args_list[0].args[1]["note"]["fields"] == {
        "Front": "図書",
        "Gloss": "books",
        "Reading": "(1): としょ\n(2): ずしょ",
    }


@pytest.mark.usefixtures("create_transport")
def test_create_exports_definition_lines_as_html_breaks(client, monkeypatch):
    post = Mock(side_effect=[123, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.post(
        "/api/anki/decks/1/cards",
        json=card_payload(
            settings={"Gloss": "definition"},
            values={
                "definition": "air; atmosphere (1)\r\nsomeone with no presence (3)"
            },
        ),
    )

    assert response.json() == {"note": 123}
    assert post.call_args_list[0].args[1]["note"]["fields"] == {
        "Gloss": "air; atmosphere (1)<br>someone with no presence (3)"
    }


def test_update_exports_definition_lines_without_rewriting_existing_html(
    client, monkeypatch
):
    post = Mock(side_effect=[{"Japanese": 1}, [NOTE], {"Japanese": [321]}, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.put(
        "/api/anki/decks/1/cards/123",
        json=card_payload(
            settings={"Gloss": "definition"},
            values={"definition": "<b>air</b> (1)\nsomeone with no presence (3)"},
        ),
    )

    assert response.status_code == 200
    assert post.call_args_list[-1].args == (
        "updateNoteFields",
        {
            "note": {
                "id": 123,
                "fields": {"Gloss": "<b>air</b> (1)<br>someone with no presence (3)"},
            }
        },
    )


@pytest.mark.usefixtures("create_transport")
def test_exports_explicit_values_and_generated_audio(client, monkeypatch, tmp_path):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    post = Mock(side_effect=[CAN_ADD, False, "stored.mp3", 123, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    furigana = Mock(return_value="猫[ねこ]が寝[ね]る")
    monkeypatch.setattr(anki_exporter, "add_furigana", furigana)

    response = client.post(
        "/api/anki/decks/1/cards",
        json=card_payload(
            values={"sentence": "猫が寝る", "translation": "", "unknown": "ignore"},
            audio_filename="demo.mp3",
        ),
    )

    assert response.json() == {"note": 123}
    furigana.assert_called_once_with("猫が寝る")
    assert [request.args[0] for request in post.call_args_list] == [
        "canAddNotesWithErrorDetail",
        "retrieveMediaFile",
        "storeMediaFile",
        "addNote",
        "guiEditNote",
    ]
    action, upload = post.call_args_list[2].args
    assert action == "storeMediaFile"
    assert upload["data"] == "YXVkaW8="
    assert upload["deleteExisting"] is False
    preview = post.call_args_list[0].args[1]["notes"][0]
    assert preview["fields"]["Natural Sentence Audio"] == (
        f"[sound:{upload['filename']}]"
    )
    action, params = post.call_args_list[3].args
    assert action == "addNote"
    assert params["note"]["fields"] == {
        "Expression": "猫が寝る",
        "Reading": "猫[ねこ]が寝[ね]る",
        "Natural Sentence Audio": "[sound:stored.mp3]",
    }


@pytest.mark.usefixtures("create_transport")
def test_each_export_stores_and_references_its_own_filename(
    client, monkeypatch, tmp_path
):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    uploads, notes = [], []

    def anki(action, params):
        if action == "canAddNotesWithErrorDetail":
            return CAN_ADD
        if action == "retrieveMediaFile":
            return False
        if action == "storeMediaFile":
            uploads.append(params["filename"])
            return params["filename"]
        if action == "addNote":
            notes.append(params["note"]["fields"]["Natural Sentence Audio"])
            return 123 + len(notes)

    monkeypatch.setattr(gateway_module.anki_gateway, "_post", anki)
    for _ in range(2):
        response = client.post(
            "/api/anki/decks/1/cards", json=card_payload(audio_filename="demo.mp3")
        )
        assert response.status_code == 200
    assert len(set(uploads)) == 2
    assert all(name.startswith("demo_") and name.endswith(".mp3") for name in uploads)
    assert notes == [f"[sound:{name}]" for name in uploads]


@pytest.mark.usefixtures("create_transport")
def test_word_audio_never_uses_the_sentence_recording(client, monkeypatch, tmp_path):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    (tmp_path / "word.mp3").write_bytes(b"word")
    post = Mock(side_effect=[123, None, CAN_ADD, False, "stored.mp3", 124, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    payload = card_payload(
        settings={"Front": "sentence", "Natural Audio": "audio"},
        values={"sentence": "雨が降る。"},
        audio_filename="demo.mp3",
    )
    assert client.post("/api/anki/decks/1/cards", json=payload).json() == {"note": 123}
    assert post.call_args_list[0].args[1]["note"]["fields"] == {"Front": "雨が降る。"}
    response = client.post(
        "/api/anki/decks/1/cards", json={**payload, "word_audio_filename": "word.mp3"}
    )
    assert response.json() == {"note": 124}
    assert post.call_args_list[5].args[1]["note"]["fields"]["Natural Audio"] == (
        "[sound:stored.mp3]"
    )
    assert post.call_args_list[4].args[1]["data"] == "d29yZA=="
    assert (
        client.post(
            "/api/anki/decks/1/cards",
            json={**payload, "word_audio_filename": "demo.mp3"},
        ).status_code
        == 400
    )


@pytest.mark.usefixtures("create_transport")
def test_create_uploads_two_distinct_recordings(client, monkeypatch, tmp_path):
    (tmp_path / "sentence.mp3").write_bytes(b"sentence")
    (tmp_path / "word.mp3").write_bytes(b"word")
    post = Mock(
        side_effect=[
            CAN_ADD,
            False,
            "stored-sentence.mp3",
            False,
            "stored-word.mp3",
            123,
            None,
        ]
    )
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    result = client.post(
        "/api/anki/decks/1/cards",
        json=card_payload(
            audio_filename="sentence.mp3", word_audio_filename="word.mp3"
        ),
    )
    assert result.json() == {"note": 123}
    uploads = [
        call.args[1] for call in post.call_args_list if call.args[0] == "storeMediaFile"
    ]
    assert [upload["data"] for upload in uploads] == ["c2VudGVuY2U=", "d29yZA=="]
    assert uploads[0]["filename"] != uploads[1]["filename"]
    assert (
        post.call_args_list[5].args[1]["note"]["fields"].items()
        >= {
            "Natural Sentence Audio": "[sound:stored-sentence.mp3]",
            "Natural Audio": "[sound:stored-word.mp3]",
        }.items()
    )


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({}, {}),
        (
            {"sentence": "猫", "sentence_furigana": "手入力", "translation": "Cat"},
            {"Expression": "猫", "Reading": "手入力", "Gloss": "Cat"},
        ),
    ],
)
@pytest.mark.usefixtures("create_transport")
def test_explicit_values_do_not_use_sample_or_replace_reading(
    client, monkeypatch, values, expected
):
    post = Mock(return_value=123)
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    furigana = Mock()
    monkeypatch.setattr(anki_exporter, "add_furigana", furigana)
    response = client.post("/api/anki/decks/1/cards", json=card_payload(values=values))
    if values:
        assert response.json() == {"note": 123}
        assert post.call_args_list[0].args[1]["note"]["fields"] == expected
    else:
        assert response.status_code == 400
        post.assert_not_called()
    furigana.assert_not_called()


@pytest.mark.parametrize(
    ("filename", "status"),
    [("../demo.mp3", 400), ("sub\\demo.mp3", 400), ("missing.mp3", 404)],
)
@pytest.mark.usefixtures("create_transport")
def test_rejects_unsafe_or_missing_audio(
    client, monkeypatch, tmp_path, filename, status
):
    post = Mock()
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    response = client.post(
        "/api/anki/decks/1/cards", json=card_payload(audio_filename=filename)
    )
    assert response.status_code == status
    post.assert_not_called()


@pytest.mark.usefixtures("create_transport")
def test_media_failure_does_not_create_note(client, monkeypatch, tmp_path):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    post = Mock(side_effect=[CAN_ADD, False, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    response = client.post(
        "/api/anki/decks/1/cards", json=card_payload(audio_filename="demo.mp3")
    )
    assert response.status_code == 400
    assert response.json() == {"error": "Failed to store audio in Anki"}
    assert [request.args[0] for request in post.call_args_list] == [
        "canAddNotesWithErrorDetail",
        "retrieveMediaFile",
        "storeMediaFile",
    ]


@pytest.mark.parametrize(
    ("detail", "status", "message"),
    [
        (
            "Cannot create note because it is a DUPLICATE",
            409,
            "update it in the exporter",
        ),
        ("First field is empty", 400, "First field is empty"),
    ],
)
@pytest.mark.usefixtures("create_transport")
def test_rejected_anki_preflight_never_uploads_media(
    client, monkeypatch, tmp_path, detail, status, message
):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    post = Mock(return_value=[{"canAdd": False, "error": detail}])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.post(
        "/api/anki/decks/1/cards", json=card_payload(audio_filename="demo.mp3")
    )

    assert response.status_code == status
    assert message in response.json()["error"]
    assert [request.args[0] for request in post.call_args_list] == [
        "canAddNotesWithErrorDetail"
    ]


@pytest.mark.usefixtures("create_transport")
def test_malformed_anki_preflight_never_uploads_media(client, monkeypatch, tmp_path):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    post = Mock(return_value=[])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    response = client.post(
        "/api/anki/decks/1/cards", json=card_payload(audio_filename="demo.mp3")
    )
    assert response.status_code == 502
    assert [request.args[0] for request in post.call_args_list] == [
        "canAddNotesWithErrorDetail"
    ]


@pytest.mark.parametrize(
    ("add_error", "same_name", "status", "deletes"),
    [
        ("duplicate", True, 409, True),
        ("duplicate", False, 409, False),
        ("unknown", True, 502, False),
        ("timeout", True, 502, False),
    ],
)
@pytest.mark.usefixtures("create_transport")
def test_anki_add_failure_only_cleans_up_confirmed_owned_media(
    client, monkeypatch, tmp_path, add_error, same_name, status, deletes
):
    (tmp_path / "demo.mp3").write_bytes(b"audio")

    def anki(url, *, json):
        action = json["action"]
        if action == "addNote" and add_error == "timeout":
            raise Timeout("Response timed out")
        if action == "addNote" and add_error == "unknown":
            raise ServiceError("Anki outcome unknown")
        result, error = {
            "canAddNotesWithErrorDetail": (CAN_ADD, None),
            "retrieveMediaFile": (False, None),
            "storeMediaFile": (
                json["params"].get("filename") if same_name else "other.mp3",
                None,
            ),
            "addNote": (None, "cannot create note because it is a duplicate"),
            "deleteMediaFile": (None, None),
        }[action]
        return Mock(
            status_code=200, json=Mock(return_value={"result": result, "error": error})
        )

    post = Mock(side_effect=anki)
    monkeypatch.setattr("requests.post", post)

    response = client.post(
        "/api/anki/decks/1/cards", json=card_payload(audio_filename="demo.mp3")
    )

    assert response.status_code == status
    actions = [request.kwargs["json"]["action"] for request in post.call_args_list]
    assert actions == [
        "canAddNotesWithErrorDetail",
        "retrieveMediaFile",
        "storeMediaFile",
        "addNote",
    ] + (["deleteMediaFile"] if deletes else [])
    if deletes:
        assert post.call_args_list[4].kwargs["json"]["params"] == {
            "filename": post.call_args_list[2].kwargs["json"]["params"]["filename"]
        }


@pytest.mark.usefixtures("create_transport")
def test_anki_never_overwrites_or_deletes_a_preexisting_media_name(
    client, monkeypatch, tmp_path
):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    post = Mock(side_effect=[CAN_ADD, "ZXhpc3Rpbmc="])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.post(
        "/api/anki/decks/1/cards", json=card_payload(audio_filename="demo.mp3")
    )

    assert response.status_code == 502
    assert [request.args[0] for request in post.call_args_list] == [
        "canAddNotesWithErrorDetail",
        "retrieveMediaFile",
    ]


NOTE = {
    "noteId": 123,
    "modelName": "Custom",
    "cards": [321],
    "fields": {
        "Expression": {"value": "猫がいる"},
        "Natural Audio": {"value": "[sound:keep.mp3]"},
        "Natural Sentence Audio": {"value": "[sound:previous.mp3]"},
        "Gloss": {"value": "Previous gloss"},
        "Reading": {"value": "Existing reading"},
    },
}


def test_fake_gateway_round_trip_through_export_api(client, monkeypatch, tmp_path):
    gateway = FakeAnkiGateway(
        decks={"Japanese": 1, "Japanese::Extra": 2},
        models={"Custom": 7},
        model_fields={"Custom": MODEL_FIELDS},
    )
    monkeypatch.setattr(gateway_module, "anki_gateway", gateway)
    (tmp_path / "clip.mp3").write_bytes(b"clip")
    values = {
        "sentence": "猫がいる",
        "sentence_furigana": "猫[ねこ]がいる",
        "translation": "A cat",
    }
    assert client.post(
        "/api/anki/decks/1/cards",
        json=card_payload(values=values, audio_filename="clip.mp3"),
    ).json() == {"note": 123}
    assert client.post(
        "/api/anki/decks/2/cards",
        json=card_payload(
            deck_name="Japanese::Extra", values={**values, "sentence": "猫が寝る"}
        ),
    ).json() == {"note": 124}
    [filename] = gateway.media
    assert gateway.media[filename] == b"clip"
    lookup = client.get(
        "/api/anki/decks/1/notes", params={"query": "猫", "model_id": 7}
    )
    assert [note["note_id"] for note in lookup.json()["notes"]] == [123]
    assert (
        lookup.json()["notes"][0]["fields"]["Natural Sentence Audio"]
        == f"[sound:{filename}]"
    )
    gateway.notes[123].fields["Natural Audio"] = ""
    update = client.put(
        "/api/anki/decks/1/cards/123",
        json=card_payload(values={"translation": "There is a cat"}),
    )
    assert update.json() == {"note": 123, "fields": {"Gloss": "There is a cat"}}
    assert gateway.notes[123].fields["Gloss"] == "There is a cat"


def test_find_update_targets_in_the_exact_deck(client, monkeypatch):
    full_value = "猫" * 160 + "<br>Full saved definition"
    target = {**NOTE, "fields": {**NOTE["fields"], "Gloss": {"value": full_value}}}
    sibling = {**NOTE, "noteId": 456, "cards": [654]}
    post = Mock(
        side_effect=[
            {"Japanese": 1, "Japanese::Extra": 2},
            [123, 456],
            [target, sibling],
            {"Japanese": [321], "Japanese::Extra": [654]},
        ]
    )
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.get("/api/anki/decks/1/notes", params={"query": "猫"})

    assert response.json() == {
        "notes": [
            {
                "note_id": 123,
                "model_name": "Custom",
                "fields": {
                    key: data["value"] for key, data in target["fields"].items()
                },
            }
        ]
    }
    assert post.call_args_list[1].args == (
        "findNotes",
        {"query": '"deck:Japanese" "猫"'},
    )


@pytest.mark.parametrize(("query", "suffix"), [("覆う", "う"), ("覆える", "える")])
def test_find_japanese_update_targets_for_configured_deck_and_model(
    client, monkeypatch, query, suffix
):
    deck_id, model_id = 1697084388207, 1678873030297
    fields = {"Expression": {"value": f"覆[おお]{suffix}"}}
    target = {**NOTE, "modelName": "日本語単語", "fields": fields}
    subdeck = {**target, "noteId": 456, "cards": [654]}
    other_model = {**target, "noteId": 789, "modelName": "Other", "cards": [987]}
    post = Mock(
        side_effect=[
            {"日本語": deck_id, "日本語::例文": 2},
            [{"id": model_id, "name": "日本語単語"}],
            [123, 456, 789],
            [target, subdeck, other_model],
            {"日本語": [321], "日本語::例文": [654]},
        ]
    )
    gateway = AnkiConnectGateway("http://anki.test")
    monkeypatch.setattr(gateway, "_post", post)
    monkeypatch.setattr(gateway_module, "anki_gateway", gateway)

    response = client.get(
        f"/api/anki/decks/{deck_id}/notes",
        params={"query": query, "model_id": model_id},
    )

    assert response.status_code == 200
    assert response.json() == {
        "notes": [
            {
                "note_id": 123,
                "model_name": "日本語単語",
                "fields": {"Expression": f"覆[おお]{suffix}"},
            },
        ],
    }
    assert post.call_args_list[1].args == (
        "findModelsById",
        {"modelIds": [model_id]},
    )
    assert post.call_args_list[2].args == (
        "findNotes",
        {
            "query": f'"deck:日本語" ("{query}" OR '
            rf'"re:(?:覆| ?覆\[[ぁ-ゖゝゞァ-ヺヽヾー]+\]){suffix}")',
        },
    )
    assert post.call_args_list[4].args == ("getDecks", {"cards": [321, 654]})


@pytest.mark.parametrize(
    ("sentence", "written", "word", "reading", "entries"),
    [
        (
            "今日、水を飲んだ。",
            "水",
            "水",
            "みず",
            [
                ("水[みず]", ""),
                ("水", "みず"),
                ("水", ""),
                ("水[すい]", ""),
                ("水", "すい"),
            ],
        ),
        (
            "この本は高かった。",
            "高かった",
            "高い",
            "たかい",
            [
                ("高い[たかい]", ""),
                ("高い", "たかい"),
                ("高い", ""),
                ("高い[こうい]", ""),
                ("高い", "こうい"),
            ],
        ),
        (
            "図書館は静かだった。",
            "静かだった",
            "静か",
            "しずか",
            [
                ("静か[しずか]", ""),
                ("静か", "しずか"),
                ("静か", ""),
                ("静か[せいか]", ""),
                ("静か", "せいか"),
            ],
        ),
        (
            "今日、水を飲んだ。",
            "飲んだ",
            "飲む",
            "のむ",
            [
                ("飲む", "のむ"),
                ("<b>飲[の]む</b>", ""),
                ("飲む", "いんむ"),
                ("飲[いん]む", ""),
                ("水を飲む", "のむ"),
                ("飲む", ""),
                ("飲む", "のむ・いんむ"),
                ("飲む[のむ]", ""),
            ],
        ),
        (
            "今日、ご飯を食べた。",
            "食べた",
            "食べる",
            "たべる",
            [
                ("食べる[たべる]", ""),
                ("食べる", "たべる"),
                ("食べる", ""),
                ("食べる[くべる]", "たべる"),
                ("食[く]べる", ""),
                ("食べる", "くべる"),
                ("ご飯を食べる[たべる]", ""),
            ],
        ),
    ],
    ids=["noun", "i-adjective", "na-adjective", "godan", "ichidan"],
)
@pytest.mark.parametrize("select_written", [False, True], ids=["base", "written"])
def test_prepare_and_lookup_use_the_exact_base_word_reading(
    client,
    monkeypatch,
    create_transport,
    sentence,
    written,
    word,
    reading,
    entries,
    select_written,
):
    draft = client.post("/api/anki/prepare", json={"sentence": sentence})
    assert draft.status_code == 200
    candidate = next(item for item in draft.json()["words"] if item["word"] == word)
    assert candidate["values"]["conjugation"] == written

    generate = Mock(
        side_effect=lambda form: {"filename": f"Yui_{form['filename']}_01.mp3"}
    )
    monkeypatch.setattr(anki_prepare_service.tts_service, "generate_speech", generate)
    response = client.post(
        "/api/anki/prepare",
        json={
            "sentence": sentence,
            "word": written if select_written else candidate["word"],
            "include_word_audio": True,
            "word_audio_voice": {
                "mode": "clone",
                "lang": "Japanese",
                "name": "Yui",
                "ref": "Calm",
            },
        },
    )
    assert response.status_code == 200
    prepared = response.json()
    assert prepared["selected_word"] == word
    assert prepared["values"]["kanji"] == word
    assert prepared["values"]["hiragana"] == reading
    assert prepared["values"]["sentence"] == sentence
    assert prepared["values"]["conjugation"] == written
    generate.assert_called_once()
    audio_request = generate.call_args.args[0]
    assert audio_request["text"] == word
    assert re.fullmatch(
        rf"anki-word-{re.escape(word)}-[0-9a-f]{{32}}", audio_request["filename"]
    )
    assert prepared["word_audio_filename"] == f"Yui_{audio_request['filename']}_01.mp3"

    notes = [
        {
            **NOTE,
            "noteId": index,
            "cards": [index],
            "fields": {"Expression": {"value": written}, "Reading": {"value": kana}},
        }
        for index, (written, kana) in enumerate(entries, start=1)
    ]
    ids = list(range(1, len(notes) + 1))
    post = Mock(side_effect=[ids, notes, {"Japanese": ids}])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.get(
        "/api/anki/decks/1/notes",
        params={
            "query": prepared["selected_word"],
            "reading": prepared["values"]["hiragana"],
        },
    )

    assert response.status_code == 200
    expected_ids = [1, 2, 8] if word == "飲む" else [1, 2]
    assert [note["note_id"] for note in response.json()["notes"]] == expected_ids
    action, params = post.call_args_list[0].args
    assert action == "findNotes"
    assert f'"{word}"' in params["query"]
    if written != word:
        assert written not in params["query"]


@pytest.mark.parametrize(
    ("sentence", "written", "base", "existing_key"),
    [
        ("今日、水を飲んだ。", "飲んだ", "飲む", "呑む"),
        ("今日、ご飯を食べた。", "食べた", "食べる", "食べる"),
        ("今日、ご飯を食べた。", "食べた", "食べる", ""),
    ],
    ids=["different-plain-key", "same-plain-key", "blank-key"],
)
def test_create_writes_and_update_preserves_nonblank_note_keys(
    client, monkeypatch, create_transport, sentence, written, base, existing_key
):
    prepared = client.post(
        "/api/anki/prepare", json={"sentence": sentence, "word": written}
    )
    assert prepared.status_code == 200
    values = prepared.json()["values"]
    mapping = {
        "Front": "kanji",
        "Sentence": "sentence",
        "Sentence Furigana": "sentence_furigana",
        "Conjugation": "conjugation",
        "Gloss": "definition",
    }
    monkeypatch.setattr(
        gateway_module.anki_gateway, "get_model_fields", lambda _: list(mapping)
    )
    target = {
        **NOTE,
        "fields": {field: {"value": ""} for field in mapping}
        | {"Front": {"value": existing_key}},
    }
    post = Mock(side_effect=[124, None, [target], {"Japanese": [321]}, None])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)
    definition = "Revised definition"
    payload = card_payload(
        settings=mapping, values={**values, "definition": definition}
    )
    sentence_fields = {
        "Sentence": sentence,
        "Sentence Furigana": values["sentence_furigana"],
        "Conjugation": written,
    }
    assert "[" in sentence_fields["Sentence Furigana"]
    assert sentence_fields["Sentence Furigana"] != sentence
    create_fields = {"Front": base, "Gloss": definition, **sentence_fields}

    created = client.post("/api/anki/decks/1/cards", json=payload)
    assert created.status_code == 200
    assert created.json() == {"note": 124}
    action, params = post.call_args_list[0].args
    assert action == "addNote"
    assert params["note"]["fields"] == create_fields

    updated = client.put("/api/anki/decks/1/cards/123", json=payload)
    assert updated.status_code == 200
    updated_fields = dict(create_fields)
    if existing_key:
        del updated_fields["Front"]
    assert updated.json() == {"note": 123, "fields": updated_fields}
    assert post.call_args_list[-1].args == (
        "updateNoteFields",
        {"note": {"id": 123, "fields": updated_fields}},
    )


@pytest.mark.parametrize(
    ("notes", "decks", "status"),
    [
        ([], None, 404),
        ([NOTE], {"Japanese::Extra": [321]}, 404),
        ([{**NOTE, "modelName": "Other"}], {"Japanese": [321]}, 400),
    ],
)
def test_update_validates_target_before_upload(
    client, monkeypatch, tmp_path, notes, decks, status
):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    post = Mock(side_effect=[{"Japanese": 1}, notes, decks])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.put(
        "/api/anki/decks/1/cards/123",
        json=card_payload(values={"sentence": "new"}, audio_filename="demo.mp3"),
    )

    assert response.status_code == status
    assert all(
        request.args[0] in {"deckNamesAndIds", "notesInfo", "getDecks"}
        for request in post.call_args_list
    )


@pytest.mark.parametrize("replace_word", [False, True])
def test_update_patches_selected_fields_and_keeps_unrelated_fields_and_media(
    client, monkeypatch, tmp_path, replace_word
):
    (tmp_path / "demo.mp3").write_bytes(b"audio")
    (tmp_path / "word.mp3").write_bytes(b"word")
    post = Mock(
        side_effect=[
            {"Japanese": 1},
            [NOTE],
            {"Japanese": [321]},
            False,
            "new.mp3",
            *([False, "word-stored.mp3"] if replace_word else []),
            None,
        ]
    )
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.put(
        "/api/anki/decks/1/cards/123",
        json=card_payload(
            settings={
                "Gloss": "translation",
                "Natural Sentence Audio": "sentence_audio",
                "Natural Audio": "audio",
                "Expression": "sentence",
                "Reading": "sentence_furigana",
            },
            values={"translation": "A cat", "audio": " ", "sentence": ""},
            audio_filename="demo.mp3",
            word_audio_filename="word.mp3" if replace_word else None,
        ),
    )

    fields = {"Gloss": "A cat", "Natural Sentence Audio": "[sound:new.mp3]"}
    if replace_word:
        fields["Natural Audio"] = "[sound:word-stored.mp3]"
    assert response.json() == {
        "note": 123,
        "fields": fields,
    }
    assert [request.args[0] for request in post.call_args_list] == [
        "deckNamesAndIds",
        "notesInfo",
        "getDecks",
        "retrieveMediaFile",
        "storeMediaFile",
        *(["retrieveMediaFile", "storeMediaFile"] if replace_word else []),
        "updateNoteFields",
    ]
    assert post.call_args_list[-1].args[1] == {
        "note": {
            "id": 123,
            "fields": fields,
        }
    }


def test_update_requires_an_explicit_non_blank_field(client, monkeypatch):
    post = Mock(side_effect=[{"Japanese": 1}, [NOTE], {"Japanese": [321]}])
    monkeypatch.setattr(gateway_module.anki_gateway, "_post", post)

    response = client.put("/api/anki/decks/1/cards/123", json=card_payload())

    assert response.status_code == 400
    assert "at least one" in response.json()["error"]
    assert post.call_count == 3


@pytest.fixture
def anki_settings_repository(monkeypatch):
    repo = FakeAnkiRepository()
    monkeypatch.setattr(
        anki_settings_service,
        "_default_service",
        anki_settings_service.AnkiSettingsService(repo),
    )
    return repo


def test_source_api_validates_filters_and_lists_fields(
    client, anki_settings_repository
):
    configs = Mock(wraps=anki_settings_repository.get_all_configs)
    anki_settings_repository.get_all_configs = configs
    anki_settings_repository.upsert_config(
        AnkiSettings(
            name="Speech",
            deck_id=1,
            deck_name="Japanese",
            model_id=2,
            model_name="Custom",
            source="tts",
        )
    )
    assert (
        client.get("/api/anki/configs?source=tts").json()["configs"][0]["source"]
        == "tts"
    )
    configs.assert_called_once_with("tts")
    assert client.get("/api/anki/configs?source=invalid").status_code == 400
    assert client.get("/api/anki/configs/fields?source=invalid").status_code == 400
    assert client.get("/api/anki/configs/fields").json() == {
        "fields": AnkiValues.attributes()
    }
    assert (
        "sentence_furigana"
        in client.get("/api/anki/configs/fields?source=tts").json()["fields"]
    )


def test_saving_config_defaults_to_mining(client, anki_settings_repository):
    save = Mock(wraps=anki_settings_repository.upsert_config)
    anki_settings_repository.upsert_config = save
    payload = {
        "name": "Example",
        "deck_id": 1,
        "deck_name": "Japanese",
        "model_id": 2,
        "model_name": "Custom",
        "settings": {"Expression": "sentence"},
    }
    for source in ("mining", "tts", "chat"):
        body = (
            payload
            if source == "mining"
            else {**payload, "source": source, "name": source}
        )
        response = client.post("/api/anki/configs", json=body)
        assert response.status_code == 200
        assert response.json()["config"]["is_default"] is False
        assert save.call_args.args[0].source == source
    assert (
        client.post(
            "/api/anki/configs", json={**payload, "source": "invalid"}
        ).status_code
        == 400
    )
    assert save.call_count == 3
    response = client.post(
        "/api/anki/configs",
        json={**payload, "name": "Default", "is_default": True, "note_id": 123},
    )
    assert response.status_code == 200
    assert response.json()["config"]["is_default"] is True
    assert "note_id" not in response.json()["config"]
    assert (
        client.post(
            "/api/anki/configs", json={**payload, "is_default": "false"}
        ).status_code
        == 400
    )


def test_config_api_reads_and_updates_by_string_id(client, anki_settings_repository):
    original = anki_settings_repository.upsert_config(
        AnkiSettings(
            name="Speech",
            deck_id=1,
            deck_name="Japanese",
            model_id=2,
            model_name="Custom",
            settings={"Expression": "sentence"},
        )
    )
    assert client.get(f"/api/anki/configs/{original.id}").json() == {
        "config": original.to_dict()
    }
    updated = client.post(
        "/api/anki/configs",
        json={**original.to_dict(), "id": original.id, "name": "Updated"},
    )
    assert updated.status_code == 200
    assert updated.json()["config"]["_id"] == original.id
    assert updated.json()["config"]["name"] == "Updated"
    assert client.get("/api/anki/configs/missing").status_code == 404
