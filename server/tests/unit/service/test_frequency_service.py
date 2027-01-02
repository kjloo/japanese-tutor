import json
from unittest.mock import Mock, call

from app.form.frequency.process_settings import ProcessSettings
from app.gateway.storage.local_mining_storage_gateway import LocalMiningStorageGateway
from app.model.content.text_content import TextContent
from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent
from app.model.short_def import ShortDef
from app.module.file_module import get_mining_storage
from app.service import frequency_service, word_service
from tests.fakes.fake_media_asset import FakeMediaAsset
from tests.fakes.fake_media_gateway import FakeMediaGateway
from tests.fakes.fake_mining_storage_gateway import FakeMiningStorageGateway


def test_replacement_gateways_receive_progress_and_mining_output(monkeypatch):
    source = TextContent("sample", FakeMediaAsset("source.txt", "猫。".encode()))
    storage = FakeMiningStorageGateway([source])
    emit = Mock()
    monkeypatch.setattr(frequency_service.socketio, "emit", emit)
    monkeypatch.setattr(word_service, "get_ignore_list", set)

    frequency_service.process_words(
        ProcessSettings([source.get_name()], False, 1, False, 1),
        None,
        storage=storage,
    )

    assert storage.outputs[source.get_name()]["猫"].frequency == 1
    assert [message.args[0] for message in emit.call_args_list] == [
        "word_check_complete",
        "progress",
    ]


def test_analyze_content_ranks_counts_and_filters(monkeypatch):
    first = JapaneseContent("猫と猫、子猫、犬")
    second = JapaneseContent("猫、犬")
    words = {
        first.sentence: ["猫", "猫", "子猫", "犬", "の"],
        second.sentence: ["猫", "犬"],
    }
    monkeypatch.setattr(frequency_service.subtitle_service, "get_base_words", words.get)
    definition = ShortDef("cat", "猫", "ねこ", "neko")
    lookup = Mock(side_effect={"猫": definition, "犬": None, "子猫": None}.get)
    monkeypatch.setattr(frequency_service.definitions, "lookup_short", lookup)

    settings = ProcessSettings(["input"], False, 2, False, 1)
    entries = frequency_service._analyze_content([first, second], {"の"}, settings)

    assert list(entries) == ["猫", "犬"]
    assert isinstance(entries["猫"], WordEntry)
    assert entries["猫"].definition is definition
    assert entries["猫"].frequency == 3
    assert entries["猫"].content == [first, first, second]
    assert entries["犬"].to_dict()["definition"] is False
    assert lookup.call_args_list == [call("猫"), call("子猫"), call("犬")]

    require_definition = ProcessSettings(["input"], False, 2, True, 1)
    assert list(
        frequency_service._analyze_content([first, second], {"の"}, require_definition)
    ) == ["猫"]
    long_words = ProcessSettings(["input"], False, 1, False, 2)
    assert list(
        frequency_service._analyze_content([first, second], {"の"}, long_words)
    ) == ["子猫"]


def _local_storage(tmp_path, files):
    media_dir = tmp_path / "input" / "sample"
    media_dir.mkdir(parents=True)
    for name, content in files.items():
        (media_dir / name).write_text(content, encoding="utf-8")
    output = tmp_path / "output"
    media = FakeMediaGateway()
    storage = LocalMiningStorageGateway(str(media_dir.parent), str(output), media)
    return storage, output / "sample", media


def test_text_export_keeps_legacy_sentence_keys(tmp_path, monkeypatch):
    storage, output_dir, _ = _local_storage(tmp_path, {"source.txt": "猫。猫。犬。"})
    monkeypatch.setattr(word_service, "get_ignore_list", set)
    monkeypatch.setattr(frequency_service.definitions, "lookup_short", lambda _: None)

    frequency_service.process_words(
        ProcessSettings(["sample"], False, 1, False, 1), None, storage=storage
    )

    with (output_dir / "sample_sub.json").open(encoding="utf-8") as output:
        exported = json.load(output)
    assert list(exported) == ["猫", "犬"]
    assert exported["猫"] == {
        "frequency": 2,
        "definition": False,
        "sentences": [
            {"sentence": "猫。", "start_time": None, "end_time": None, "audio": None}
        ]
        * 2,
    }


def test_subtitle_response_and_media_export_keep_their_shapes(
    client, tmp_path, monkeypatch
):
    storage, output_dir, media = _local_storage(
        tmp_path,
        {
            "source.vtt": "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n猫。\n\n",
            "source.mp4": "",
            "source.offset": "00:00:00.000",
        },
    )
    monkeypatch.setattr(word_service, "get_ignore_list", set)
    monkeypatch.setattr(frequency_service.definitions, "lookup_short", lambda _: None)
    emit = Mock()
    monkeypatch.setattr(frequency_service.socketio, "emit", emit)
    monkeypatch.setitem(
        client.app.dependency_overrides, get_mining_storage, lambda: storage
    )
    settings = ProcessSettings(["sample"], False, 1, False, 1)

    response = client.post(
        "/api/video/subtitles/sample",
        json={
            "inputs": settings.inputs,
            "freq_min": settings.freq_min,
            "word_check": True,
        },
    )

    assert response.status_code == 200
    content = response.json()["content"]["猫"]
    assert set(content) == {"frequency", "definition", "content"}
    assert content["frequency"] == 1
    assert content["definition"] is False
    sentence = content["content"][0]
    assert sentence["sentence"] == "猫。"
    assert sentence["start_time"] == "00:00:01.000"
    assert sentence["end_time"] == "00:00:02.000"
    assert media.extractions == []
    emit.assert_not_called()

    frequency_service.process_words(settings, None, storage=storage)

    assert sentence["audio"] == str(output_dir / "sample_0")
    assert media.extractions == [(sentence["start_time"], sentence["end_time"])]
    assert (output_dir / "sample_0.mp3").read_bytes() == b"fake mp3"
    with (output_dir / "sample_sub.json").open(encoding="utf-8") as output:
        assert json.load(output)["猫"] == {
            "frequency": 1,
            "definition": False,
            "sentences": [sentence],
        }


def test_word_check_keeps_prompt_shape_and_filters_known_word(monkeypatch):
    monkeypatch.setattr(word_service.socketio, "is_connected", lambda sid: True)
    entry = WordEntry(
        "猫", ShortDef("cat", "猫", "ねこ", "neko"), [JapaneseContent("猫。")]
    )
    update = Mock()
    emit = Mock(
        side_effect=lambda event, payload, *, to: word_service._handle_response(
            to, {"word": payload["word"], "answer": True}
        )
    )
    monkeypatch.setattr(word_service, "_update_ignore_list", update)
    monkeypatch.setattr(word_service.socketio, "emit", emit)

    assert word_service.ask_user({"猫": entry}, "client-sid") == {}
    emit.assert_called_once_with(
        "word_check",
        {
            "word": "猫",
            "frequency": 1,
            "definition": {
                "definition": "cat",
                "kanji": "猫",
                "hiragana": "ねこ",
                "romaji": "neko",
            },
        },
        to="client-sid",
    )
    update.assert_called_once_with(["猫"])


def test_cancelled_word_check_stops_before_export_or_broadcast(monkeypatch):
    sources = [Mock(get_name=Mock(return_value=name)) for name in ("abandoned", "next")]
    storage = FakeMiningStorageGateway(sources)
    entries = {"猫": WordEntry("猫")}
    analyze = Mock(return_value=entries)
    emit = Mock()
    update = Mock()
    monkeypatch.setattr(frequency_service, "_process_input", analyze)
    monkeypatch.setattr(frequency_service.socketio, "emit", emit)
    monkeypatch.setattr(word_service, "_update_ignore_list", update)

    def cancel(entries, sid):
        raise word_service.WordCheckCancelledError

    ask = Mock(side_effect=cancel)
    monkeypatch.setattr(word_service, "ask_user", ask)
    settings = ProcessSettings.from_json({"inputs": ["abandoned", "next"]})

    frequency_service.process_words(settings, "departed", storage=storage)

    analyze.assert_called_once_with(sources[0], settings)
    ask.assert_called_once_with(entries, "departed")
    assert not storage.outputs
    for source in sources:
        source.download_media.assert_not_called()
    emit.assert_not_called()
    update.assert_not_called()


def test_process_words_completes_word_check_after_all_inputs(monkeypatch):
    sources = [Mock(get_name=Mock(return_value=name)) for name in ("first", "second")]
    storage = FakeMiningStorageGateway(sources)
    monkeypatch.setattr(frequency_service, "_analyze_content", Mock(return_value={}))
    calls = Mock()
    calls.ask_user.return_value = {}
    monkeypatch.setattr(frequency_service.word_service, "ask_user", calls.ask_user)
    monkeypatch.setattr(frequency_service.socketio, "emit", calls.emit)

    frequency_service.process_words(
        ProcessSettings.from_json({"inputs": ["first", "second"]}),
        "client-sid",
        storage=storage,
    )

    relevant_calls = [
        recorded
        for recorded in calls.mock_calls
        if recorded[0] == "ask_user" or recorded.args[0] == "word_check_complete"
    ]
    assert relevant_calls == [
        call.ask_user({}, "client-sid"),
        call.ask_user({}, "client-sid"),
        call.emit("word_check_complete", {}),
    ]


def test_process_video_without_word_check_does_not_emit_completion(monkeypatch):
    storage = Mock(get_video_by_name=Mock(return_value=Mock()))
    monkeypatch.setattr(frequency_service, "_analyze_content", Mock(return_value={}))
    emit = Mock()
    monkeypatch.setattr(frequency_service.socketio, "emit", emit)

    assert (
        frequency_service.process_video(
            ProcessSettings.from_json({"inputs": ["video"], "word_check": False}),
            storage=storage,
        )
        == {}
    )
    emit.assert_not_called()
