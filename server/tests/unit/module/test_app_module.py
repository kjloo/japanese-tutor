import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.module import app_module
from app.module.config.llm_config import LLMConfig


@pytest.mark.parametrize("has_favicon", [True, False])
def test_built_client_serves_public_favicon(tmp_path, monkeypatch, has_favicon):
    index = tmp_path / "index.html"
    index.write_text('<link rel="icon" href="/jffav1.png">')
    icon = tmp_path / "jffav1.png"
    if has_favicon:
        icon.write_bytes(b"favicon")
    monkeypatch.setattr(app_module, "INDEX_FILE", index)
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        response = client.get("/jffav1.png")
        assert response.status_code == (200 if has_favicon else 404)
        if has_favicon:
            assert response.headers["content-type"] == "image/png"
            assert response.content == icon.read_bytes()


def test_built_client_serves_known_browser_routes(tmp_path, monkeypatch):
    index = tmp_path / "index.html"
    index.write_text("<html>Japanese Tutor</html>")
    monkeypatch.setattr(app_module, "INDEX_FILE", index)
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        assert client.get("/api/system/capabilities").json() == {
            "chat": True,
            "tts": True,
        }
        assert client.get("/api/capabilities").status_code == 404
        for path in ("/", "/mine", "/chat", "/tts"):
            assert client.get(path).text == index.read_text()
        assert client.get("/api/missing").status_code == 404


def test_none_mode_only_serves_mining(tmp_path, monkeypatch):
    index = tmp_path / "index.html"
    index.write_text("<html>Japanese Tutor</html>")
    (tmp_path / "clip.mp3").write_bytes(b"audio")
    monkeypatch.setattr(app_module, "INDEX_FILE", index)
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path)
    monkeypatch.delenv("LLM_PROVIDER")
    monkeypatch.setattr(app_module.config, "LLM_CONFIG", LLMConfig({}))
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        assert client.get("/api/system/capabilities").json() == {
            "chat": False,
            "tts": False,
        }
        assert client.get("/mine").text == index.read_text()
        assert "/api/frequency" in client.get("/openapi.json").text
        for path in (
            "/chat",
            "/tts",
            "/api/llm/status",
            "/api/speech/status",
            "/api/speech/profiles",
            "/api/speech/languages",
            "/api/speech/output/clip.mp3",
        ):
            assert client.get(path).status_code == 404
        assert client.post("/api/llm/generate", json={}).status_code == 404
        assert client.post("/api/llm/describe", json={}).status_code == 404
        assert client.post("/api/speech/generate", json={}).status_code == 404


def test_speech_output_serves_only_top_level_mp3s(tmp_path, monkeypatch):
    for name in (
        "clip.mp3",
        "show/show_0.mp3",
        "show/show_sub.json",
        "mine/mine_sub.json",
        "notes.json",
        "folder.mp3/inner.mp3",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(name.encode())
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path)
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        response = client.get("/api/speech/output/clip.mp3")
        assert response.status_code == 200
        assert response.content == b"clip.mp3"
        for path in (
            "show/show_0.mp3",
            "show/show_sub.json",
            "show%2Fshow_0.mp3",
            "mine/mine_sub.json",
            "notes.json",
            "folder.mp3",
            "folder.mp3/inner.mp3",
            "show",
        ):
            assert client.get(f"/api/speech/output/{path}").status_code == 404, path
