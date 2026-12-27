from unittest.mock import Mock

import pytest

from app.service.anki import anki_prepare_service


def test_prepare_uses_configured_translation_and_local_dictionary(client, monkeypatch):
    translate = Mock(return_value=" The cat and dog ran. ")
    monkeypatch.setattr(anki_prepare_service.llm_gateway, "chat", translate)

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
    assert data["values"]["translation"] == data["translation"]
    assert translate.call_args.args[0][-1] == {
        "role": "user",
        "content": "猫と犬が走った。",
    }


def test_prepare_uses_exact_word_and_retains_lookup_when_translation_fails(
    client, monkeypatch
):
    monkeypatch.setattr(
        anki_prepare_service.llm_gateway,
        "chat",
        Mock(side_effect=RuntimeError("offline")),
    )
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
    monkeypatch.setattr(
        anki_prepare_service.llm_gateway, "chat", Mock(return_value=None)
    )
    response = client.post("/api/anki/prepare", json={"sentence": "。"})
    assert response.json() == {
        "sentence_furigana": "。",
        "translation": None,
        "words": [],
        "selected_word": None,
        "values": {"sentence": "。", "sentence_furigana": "。"},
    }


@pytest.mark.parametrize("options", [{}, {"include_translation": False}])
def test_prepare_skips_provider_without_translation_opt_in(
    client, monkeypatch, options
):
    translate = Mock(return_value="The cat sleeps.")
    monkeypatch.setattr(anki_prepare_service.llm_gateway, "chat", translate)
    response = client.post(
        "/api/anki/prepare", json={"sentence": "猫が寝る。", **options}
    )

    assert response.status_code == 200
    translate.assert_not_called()
    data = response.json()
    assert data["translation"] is None
    assert "translation" not in data["values"]
    assert "cat" in data["values"]["definition"]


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
