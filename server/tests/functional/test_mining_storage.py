from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller import video_controller
from app.controller.io_controller import io_routes
from app.form.frequency.process_settings import ProcessSettings
from app.model.content.audio_clip import AudioClip
from app.model.content.video_content import VideoContent
from app.module.app_module import handle_forbidden
from app.module.file_module import get_mining_storage
from app.service import frequency_service, word_service
from tests.fakes.fake_media_asset import FakeMediaAsset
from tests.fakes.fake_media_gateway import FakeMediaGateway
from tests.fakes.fake_mining_storage_gateway import FakeMiningStorageGateway


@pytest.fixture
def client():
    app = FastAPI()
    app.add_exception_handler(PermissionError, handle_forbidden)
    app.include_router(io_routes)
    app.include_router(video_controller.video_routes)
    with TestClient(app) as test_client:
        yield test_client


def test_lists_inputs_from_replacement_storage(client):
    storage = FakeMiningStorageGateway([SimpleNamespace(get_name=lambda: "sample")])
    client.app.dependency_overrides[get_mining_storage] = lambda: storage
    assert client.get("/api/io/inputs").json() == {"inputs": ["sample"]}


@pytest.mark.parametrize("headers", [{}, {"Range": "bytes=1-2"}], ids=["full", "range"])
def test_unreadable_video_returns_forbidden(client, headers, monkeypatch):
    video = FakeMediaAsset("clip.mp4", b"video")

    @contextmanager
    def unreadable():
        raise PermissionError("Cannot open video")
        yield

    monkeypatch.setattr(video, "open", unreadable)
    storage = FakeMiningStorageGateway(
        [SimpleNamespace(get_name=lambda: "sample", video=video)]
    )
    client.app.dependency_overrides[get_mining_storage] = lambda: storage

    response = client.get("/api/video/stream/sample", headers=headers)

    assert response.status_code == 403
    assert response.json() == {"error": "Forbidden"}


def test_mines_and_streams_without_local_paths(client, monkeypatch):
    media = FakeMediaGateway()
    video = FakeMediaAsset("clip.mp4", b"a" * (2 * 1024 * 1024 + 1))
    subtitles = FakeMediaAsset("clip.srt", b"unused by fake converter")
    storage = FakeMiningStorageGateway([])
    storage.source_content.append(
        VideoContent(
            "sample", subtitles, video, media=media, save_clip=storage.save_clip
        )
    )
    client.app.dependency_overrides[get_mining_storage] = lambda: storage
    monkeypatch.setattr(word_service, "get_ignore_list", set)

    response = client.get(
        "/api/video/stream/sample", headers={"Range": "bytes=1-2097152"}
    )
    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 1-2097152/2097153"
    assert len(response.content) == 2097152
    assert video.reader is not None and video.reader.closed

    response = client.get("/api/video/stream/sample")
    assert response.content == video.data
    assert video.reader is not None and video.reader.closed

    payload = {"inputs": ["sample"], "freq_min": 1, "word_check": False}
    response = client.post("/api/video/subtitles/sample", json=payload)
    assert response.status_code == 200
    assert response.json()["content"]["猫"]["content"][0]["audio"] == "sample_0"

    frequency_service.process_words(
        ProcessSettings.from_json(payload), None, storage=storage
    )

    assert storage.outputs["sample"]["猫"].frequency == 1
    assert storage.clips == {AudioClip("sample", 0): b"fake mp3"}
    assert media.extractions == [("00:00:01.000", "00:00:02.000")]
