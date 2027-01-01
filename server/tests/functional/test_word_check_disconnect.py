import json
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.controller import frequency_controller
from app.main import app
from app.model.frequency.word_entry import WordEntry
from app.module.socket_module import socketio
from app.service import frequency_service, word_service
from tests.fakes.fake_mining_storage_gateway import FakeMiningStorageGateway


def _start_word_check(ws, client, source):
    assert ws.receive_text().startswith("0")
    ws.send_text("40")
    connection = ws.receive_text()
    assert connection.startswith("40")
    sid = json.loads(connection[2:])["sid"]
    response = client.post(
        "/api/frequency/process",
        json={"inputs": [source], "word_check_sid": sid, "word_check": True},
    )
    assert response.status_code == 200, response.text
    packet = ws.receive_text()
    assert packet.startswith("42")
    event, prompt = json.loads(packet[2:])
    assert (event, prompt["word"]) == ("word_check", source)
    return sid


def test_disconnect_releases_only_the_abandoned_word_check_worker(monkeypatch):
    sources = [
        Mock(get_name=Mock(return_value=name)) for name in ("active", "abandoned")
    ]
    storage = FakeMiningStorageGateway(sources)
    monkeypatch.setattr(frequency_service, "get_mining_storage", lambda: storage)
    monkeypatch.setattr(
        frequency_service,
        "_process_input",
        lambda source, _: {source.get_name(): WordEntry(source.get_name())},
    )
    monkeypatch.setattr(word_service, "_pending_responses", {})
    update = Mock()
    monkeypatch.setattr(word_service, "_update_ignore_list", update)
    workers = []

    def capture_worker(**kwargs):
        worker = Thread(daemon=True, **kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(
        frequency_controller, "threading", SimpleNamespace(Thread=capture_worker)
    )
    path = "/socket.io/?EIO=4&transport=websocket"
    headers = {"upgrade": "websocket"}
    with TestClient(app) as client, client.websocket_connect(
        path, headers=headers
    ) as active:
        active_sid = _start_word_check(active, client, "active")
        with client.websocket_connect(path, headers=headers) as abandoned:
            abandoned_sid = _start_word_check(abandoned, client, "abandoned")
            abandoned.send_text("41")
            workers[1].join(2)

        try:
            assert not socketio.is_connected(abandoned_sid)
            assert socketio.is_connected(active_sid)
            assert not workers[1].is_alive(), "Disconnected SID left its worker waiting"
            assert set(word_service._pending_responses) == {active_sid}
            assert not storage.outputs
            sources[1].download_media.assert_not_called()
            update.assert_not_called()

            active.send_text('42["word_response",{"word":"active","answer":true}]')
            workers[0].join(2)
            assert not workers[0].is_alive()
            assert not word_service._pending_responses
            assert storage.outputs == {"active": {}}
            update.assert_called_once_with(["active"])
        finally:
            for sid, word in ((abandoned_sid, "abandoned"), (active_sid, "active")):
                word_service._handle_response(sid, {"word": word, "answer": False})
            for worker in workers:
                worker.join(2)
