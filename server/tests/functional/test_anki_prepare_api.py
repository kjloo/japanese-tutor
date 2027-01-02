from unittest.mock import Mock

import pytest

from app.service.anki import anki_prepare_service
from app.service.llm import translation_service


@pytest.mark.parametrize("sentence", ["", "布で覆った。"])
def test_prepare_uses_english_jmdict_part_of_speech(client, sentence):
    response = client.post(
        "/api/anki/prepare", json={"sentence": sentence, "word": "覆う"}
    )

    assert response.status_code == 200
    data = response.json()
    expected = "Godan verb with 'u' ending, Transitive verb"
    assert data["selected_word"] == "覆う"
    assert data["values"]["part_of_speech"] == expected
    if sentence:
        candidate = next(item for item in data["words"] if item["word"] == "覆う")
        assert candidate["values"]["part_of_speech"] == expected


def test_prepare_omits_part_of_speech_when_word_is_not_in_dictionary(client):
    response = client.post("/api/anki/prepare", json={"word": "ぴゃぴゃぴゃぴゃ"})

    assert response.status_code == 200
    assert "part_of_speech" not in response.json()["values"]
    assert "romaji" not in response.json()["values"]


@pytest.mark.parametrize(
    ("word", "hiragana", "romaji"),
    [("段階", "だんかい", "dankai"), ("団体", "だんたい", "dantai")],
)
def test_prepare_supplies_romaji_without_mora_spaces(client, word, hiragana, romaji):
    response = client.post("/api/anki/prepare", json={"word": word})

    assert response.status_code == 200
    values = response.json()["values"]
    assert values["hiragana"] == hiragana
    assert values["romaji"] == romaji


def test_prepare_supplies_word_fields_without_a_sentence(client, monkeypatch):
    translate = Mock()
    monkeypatch.setattr(translation_service.llm_gateway, "chat", translate)

    response = client.post(
        "/api/anki/prepare", json={"word": "走る", "include_translation": True}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["selected_word"] == "走る"
    assert data["values"]["kanji"] == "走る"
    assert data["values"]["hiragana"] == "はしる"
    assert not data["values"].get("sentence")
    translate.assert_not_called()


def test_prepare_uses_configured_translation_and_local_dictionary(client, monkeypatch):
    translate = Mock(return_value=" The cat and dog ran. ")
    monkeypatch.setattr(translation_service.llm_gateway, "chat", translate)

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
    assert data["values"]["romaji"] == "neko"
    assert data["values"]["part_of_speech"] == "Noun"
    assert "cat" in data["values"]["definition"]
    assert data["values"]["pitch_accent"] == "1"
    assert data["values"]["conjugation"] == "猫"
    verb = data["words"][-1]["values"]
    assert verb["conjugation"] == "走った"
    assert data["values"]["translation"] == data["translation"]
    assert translate.call_args.args[0][-1] == {
        "role": "user",
        "content": "猫と犬が走った。",
    }


@pytest.mark.parametrize(
    ("sentence", "word", "written_form"),
    [
        ("今日、走った。", "走る", "走った"),
        ("牧場に行ったついでに、新鮮なソフトクリームも食べてきたよ！", "牧場", "牧場"),
        ("昨日は走らなかった。今日は走る。", "走る", "走らなかった"),
        ("静かに走って、休んだ。", "走る", "走って"),
        ("毎日走れば、体力がつく。", "走る", "走れば"),
        ("この本は高くない。", "高い", "高くない"),
        ("この本は高くなかった。", "高い", "高くなかった"),
        ("この本は高く、在庫もなかった。", "高い", "高く"),
        ("ﾊﾟﾝを食べた。", "パン", "ﾊﾟﾝ"),
    ],
)
def test_prepare_uses_the_selected_words_written_form(
    client, sentence, word, written_form
):
    response = client.post(
        "/api/anki/prepare", json={"sentence": sentence, "word": word}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["selected_word"] == word
    assert data["values"]["kanji"] == word
    assert data["values"]["conjugation"] == written_form
    candidate = next(item for item in data["words"] if item["word"] == word)
    assert candidate["values"]["conjugation"] == written_form


def test_prepare_uses_exact_word_and_retains_lookup_when_translation_fails(
    client, monkeypatch
):
    monkeypatch.setattr(
        translation_service.llm_gateway,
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
    assert "conjugation" not in data["values"]
    assert "translation" not in data["values"]


def test_prepare_returns_editable_empty_word_fields_without_content(
    client, monkeypatch
):
    monkeypatch.setattr(
        translation_service.llm_gateway, "chat", Mock(return_value=None)
    )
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
    translate = Mock(return_value="The cat sleeps.")
    monkeypatch.setattr(translation_service.llm_gateway, "chat", translate)
    response = client.post(
        "/api/anki/prepare", json={"sentence": "猫が寝る。", **options}
    )

    assert response.status_code == 200
    translate.assert_not_called()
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
