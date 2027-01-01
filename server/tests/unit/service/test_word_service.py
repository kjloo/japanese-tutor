import asyncio
import json
from queue import Queue
from threading import Thread
from unittest.mock import Mock

import pytest

from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent
from app.model.short_def import ShortDef
from app.module import repository_module
from app.service import word_service
from tests.fakes.fake_word_repository import FakeWordRepository


def test_ask_user_keeps_unknown_words_and_ignores_known_words(monkeypatch):
    socket = word_service.socketio
    monkeypatch.setattr(socket, "is_connected", lambda sid: sid == "client-sid")
    update_ignore_list = Mock()
    monkeypatch.setattr(word_service, "_update_ignore_list", update_ignore_list)
    cat = ShortDef("cat", "猫", "ねこ", "neko")
    dog = ShortDef("dog", "犬", "いぬ", "inu")
    dog_entry = WordEntry("犬", dog, [JapaneseContent("犬。")] * 2)
    content = {
        "猫": WordEntry("猫", cat, [JapaneseContent("猫。")] * 3),
        "犬": dog_entry,
    }
    prompts = []

    def send_response(sid, word, answer):
        asyncio.run(
            socket.server._trigger_event(
                "word_response", "/", sid, {"word": word, "answer": answer}
            )
        )

    def respond_to_prompt(event, data, *, to):
        assert event == "word_check"
        assert to == "client-sid"
        prompts.append(data)
        if data["word"] == "猫":
            send_response("other-client", "猫", True)
            send_response("client-sid", "unprompted", True)
            send_response("client-sid", "猫", "yes")
            update_ignore_list.assert_not_called()
        send_response("client-sid", data["word"], data["word"] == "猫")

    monkeypatch.setattr(socket, "emit", respond_to_prompt)

    class NonBlockingQueue(Queue):
        def get(self, block=True, timeout=None):
            return super().get(block=False)

    monkeypatch.setattr(word_service, "Queue", NonBlockingQueue)

    assert word_service.ask_user(content, "client-sid") == {"犬": dog_entry}
    assert prompts == [
        {"word": "猫", "frequency": 3, "definition": cat.to_dict()},
        {"word": "犬", "frequency": 2, "definition": dog.to_dict()},
    ]
    send_response("client-sid", "unprompted", True)
    update_ignore_list.assert_called_once_with(["猫"])


def test_disconnect_cancels_only_its_pending_prompt(monkeypatch):
    socket = word_service.socketio
    monkeypatch.setattr(socket, "is_connected", lambda sid: True)
    monkeypatch.setattr(word_service, "_pending_responses", {})
    update = Mock()
    monkeypatch.setattr(word_service, "_update_ignore_list", update)
    prompts = Queue()
    monkeypatch.setattr(
        socket, "emit", lambda event, payload, *, to: prompts.put_nowait(to)
    )
    entries = {word: WordEntry(word) for word in ("猫", "犬")}
    outcomes = {}

    def ask(sid, word):
        try:
            outcomes[sid] = word_service.ask_user({word: entries[word]}, sid)
        except word_service.WordCheckCancelledError as error:
            outcomes[sid] = error

    abandoned = Thread(target=ask, args=("abandoned", "猫"), daemon=True)
    active = Thread(target=ask, args=("active", "犬"), daemon=True)
    abandoned.start()
    active.start()
    assert {prompts.get(timeout=2), prompts.get(timeout=2)} == {"abandoned", "active"}

    try:
        asyncio.run(
            socket.server._trigger_event(
                "disconnect", "/", "abandoned", "transport close"
            )
        )
        abandoned.join(2)
        assert not abandoned.is_alive()
        assert isinstance(outcomes["abandoned"], word_service.WordCheckCancelledError)
        assert active.is_alive()
        assert set(word_service._pending_responses) == {"active"}
        update.assert_not_called()
    finally:
        for sid, word in (("abandoned", "猫"), ("active", "犬")):
            word_service._handle_response(sid, {"word": word, "answer": False})
        abandoned.join(2)
        active.join(2)

    assert not active.is_alive()
    assert outcomes["active"] == {"犬": entries["犬"]}
    assert not word_service._pending_responses
    update.assert_not_called()


@pytest.mark.parametrize("connected_at_first_prompt", [False, True])
def test_disconnected_sid_cannot_register_next_prompt(
    monkeypatch, connected_at_first_prompt
):
    socket = word_service.socketio
    connected = connected_at_first_prompt
    monkeypatch.setattr(socket, "is_connected", lambda sid: connected)
    update = Mock()
    monkeypatch.setattr(word_service, "_update_ignore_list", update)
    prompted = []

    def respond(event, payload, *, to):
        nonlocal connected
        prompted.append(payload["word"])
        connected = False
        word_service._handle_response(to, {"word": payload["word"], "answer": False})

    monkeypatch.setattr(socket, "emit", respond)
    entries = {word: WordEntry(word) for word in ("猫", "犬")}

    with pytest.raises(word_service.WordCheckCancelledError):
        word_service.ask_user(entries, "departed")

    assert prompted == (["猫"] if connected_at_first_prompt else [])
    assert list(entries) == ["猫", "犬"]
    assert "departed" not in word_service._pending_responses
    update.assert_not_called()


def test_disconnected_sid_cancels_word_check_with_no_entries(monkeypatch):
    socket = word_service.socketio
    emit = Mock()
    monkeypatch.setattr(socket, "is_connected", lambda sid: sid != "departed")
    monkeypatch.setattr(socket, "emit", emit)

    with pytest.raises(word_service.WordCheckCancelledError):
        word_service.ask_user({}, "departed")

    assert word_service.ask_user({}, "active") == {}
    emit.assert_not_called()


def test_export_to_file_writes_canonical_ignore_list_file(monkeypatch, tmp_path):
    target = tmp_path / "server" / ".ignorelist.json"
    monkeypatch.setattr(word_service, "ignore_list", {"猫", "犬"})
    monkeypatch.setattr(word_service, "ignore_list_file", str(target))

    exported = word_service.export_to_file()

    assert set(exported) == {"猫", "犬"}
    assert set(json.loads(target.read_text(encoding="utf-8"))) == {"猫", "犬"}


@pytest.mark.parametrize(
    ("cached", "anki_words", "existing"),
    [({"猫"}, ["犬", "猫"], ["鳥"]), (set(), [], [])],
)
def test_anki_sync_persists_cached_and_anki_words_in_one_write(
    monkeypatch, cached, anki_words, existing
):
    repository = FakeWordRepository(existing)
    add_words = Mock(wraps=repository.add_words)
    monkeypatch.setattr(repository, "add_words", add_words)
    monkeypatch.setattr(repository_module, "word_repository", repository)
    monkeypatch.setattr(word_service, "ignore_list", cached.copy())
    fetch = Mock(return_value=anki_words)
    monkeypatch.setattr(word_service.anki_service, "get_cards_in_deck", fetch)

    assert set(word_service.update_from_anki(123, "Expression")) == (
        cached | set(anki_words) | set(existing)
    )
    fetch.assert_called_once_with(123, "Expression")
    add_words.assert_called_once()
    assert set(add_words.call_args.args[0]) == cached | set(anki_words)
    assert word_service.get_ignore_list() == cached | set(anki_words)


def test_anki_sync_propagates_storage_failure(monkeypatch):
    repository = FakeWordRepository()
    add_words = Mock(side_effect=RuntimeError("database unavailable"))
    monkeypatch.setattr(repository, "add_words", add_words)
    monkeypatch.setattr(repository_module, "word_repository", repository)
    monkeypatch.setattr(word_service, "ignore_list", {"猫"})
    monkeypatch.setattr(
        word_service.anki_service, "get_cards_in_deck", Mock(return_value=["犬"])
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        word_service.update_from_anki(123, "Expression")
    add_words.assert_called_once()
