from unittest.mock import Mock

import pytest

from app.gateway.translation.disabled_translation_gateway import (
    DisabledTranslationGateway,
)
from app.module import gateway_module
from app.service.anki import anki_prepare_service
from app.util.exceptions import ServiceError
from tests.fakes.fake_translation_gateway import FakeTranslationGateway


def test_prepare_supplies_word_fields_without_a_sentence(client, monkeypatch):
    translate = FakeTranslationGateway()
    monkeypatch.setattr(gateway_module, "translation_gateway", translate)

    response = client.post(
        "/api/anki/prepare", json={"word": "走る", "include_translation": True}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["selected_word"] == "走る"
    assert data["values"]["kanji"] == "走る"
    assert data["values"]["hiragana"] == "はしる"
    assert not data["values"].get("sentence")
    assert not translate.requests


def test_prepare_uses_configured_translation_and_local_dictionary(client, monkeypatch):
    translate = FakeTranslationGateway(" The cat and dog ran. ")
    monkeypatch.setattr(gateway_module, "translation_gateway", translate)

    response = client.post(
        "/api/anki/prepare",
        json={"sentence": "猫と犬が走った。", "include_translation": True},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["translation"] == "The cat and dog ran."
    assert data["sentence_furigana"].startswith("猫[ねこ]")
    assert [candidate["word"] for candidate in data["words"]] == ["猫", "犬", "走る"]
    assert data["selected_word"] == "猫"
    assert data["values"]["kanji"] == "猫"
    assert data["values"]["hiragana"] == "ねこ"
    assert data["values"]["romaji"] == "ne ko"
    assert data["values"]["part_of_speech"] == "名詞"
    assert "cat" in data["values"]["definition"]
    assert data["values"]["pitch_accent"] == "1"
    assert "conjugation" not in data["values"]
    verb = data["words"][-1]["values"]
    assert verb["conjugation"] == "五段-ラ行 (連用形-促音便)"
    assert data["values"]["translation"] == data["translation"]
    assert translate.requests == [("猫と犬が走った。", "JA", "EN")]


@pytest.mark.parametrize(
    "gateway",
    [
        DisabledTranslationGateway(),
        FakeTranslationGateway(error=ServiceError("offline")),
    ],
)
def test_prepare_uses_exact_word_and_retains_lookup_when_translation_fails(
    client, monkeypatch, gateway
):
    monkeypatch.setattr(gateway_module, "translation_gateway", gateway)
    response = client.post(
        "/api/anki/prepare",
        json={"sentence": "猫が寝る。", "word": "犬", "include_translation": True},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["translation"] is None
    assert data["selected_word"] == "犬"
    assert "dog" in data["values"]["definition"]
    assert "translation" not in data["values"]


def test_prepare_returns_editable_empty_word_fields_without_content(
    client, monkeypatch
):
    monkeypatch.setattr(gateway_module, "translation_gateway", FakeTranslationGateway())
    response = client.post("/api/anki/prepare", json={"sentence": "。"})
    assert response.json() == {
        "sentence_furigana": "。",
        "translation": None,
        "words": [],
        "selected_word": None,
        "word_audio_filename": None,
        "values": {"sentence": "。", "sentence_furigana": "。"},
    }


@pytest.mark.parametrize("options", [{}, {"include_translation": False}])
def test_prepare_skips_provider_without_translation_opt_in(
    client, monkeypatch, options
):
    translate = FakeTranslationGateway("The cat sleeps.")
    monkeypatch.setattr(gateway_module, "translation_gateway", translate)
    response = client.post(
        "/api/anki/prepare", json={"sentence": "猫が寝る。", **options}
    )

    assert response.status_code == 200
    assert not translate.requests
    data = response.json()
    assert data["translation"] is None
    assert "translation" not in data["values"]
    assert "cat" in data["values"]["definition"]


@pytest.mark.parametrize("available", [True, False])
def test_prepare_generates_only_the_selected_word_audio(client, monkeypatch, available):
    generate = Mock(
        return_value={"filename": "word-only.mp3"},
        side_effect=None if available else RuntimeError("offline"),
    )
    monkeypatch.setattr(anki_prepare_service.tts_service, "generate_speech", generate)
    voice = {"mode": "clone", "lang": "Japanese", "name": "Yui", "ref": "Calm"}
    response = client.post(
        "/api/anki/prepare",
        json={
            "sentence": "猫が寝る。",
            "word": "寝る",
            "include_word_audio": True,
            "word_audio_voice": voice,
        },
    )
    assert response.status_code == 200
    assert response.json()["word_audio_filename"] == (
        "word-only.mp3" if available else None
    )
    assert generate.call_args.args[0]["text"] == "寝る"
    assert generate.call_args.args[0]["ref"] == "Calm"
    assert response.json()["values"]["kanji"] == "寝る"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"sentence": " "},
        {"sentence": "猫", "word": 1},
        {"sentence": "猫", "include_translation": "false"},
        {"sentence": "猫", "include_translation": None},
    ],
)
def test_prepare_rejects_invalid_input(client, payload):
    assert client.post("/api/anki/prepare", json=payload).status_code == 400
