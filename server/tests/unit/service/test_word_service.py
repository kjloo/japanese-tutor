import asyncio
import json
from queue import Queue
from unittest.mock import Mock

from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent
from app.model.short_def import ShortDef
from app.service import word_service


def test_ask_user_keeps_unknown_words_and_ignores_known_words(monkeypatch):
    socket = word_service.socketio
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


def test_export_to_file_writes_canonical_ignore_list_file(monkeypatch, tmp_path):
    target = tmp_path / "server" / ".ignorelist.json"
    monkeypatch.setattr(word_service, "ignore_list", {"猫", "犬"})
    monkeypatch.setattr(word_service, "ignore_list_file", str(target))

    exported = word_service.export_to_file()

    assert set(exported) == {"猫", "犬"}
    assert set(json.loads(target.read_text(encoding="utf-8"))) == {"猫", "犬"}
