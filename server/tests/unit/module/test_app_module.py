import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.module import app_module
from app.module.config.llm_config import LLMConfig
from app.service.speech.voice_profile_repository import VoiceProfileRepository


@pytest.mark.parametrize("has_favicon", [True, False])
def test_built_client_serves_public_favicon(tmp_path, monkeypatch, has_favicon):
    index = tmp_path / "index.html"
    index.write_text('<link rel="icon" href="/japanese-tutor.svg">')
    icon = tmp_path / "japanese-tutor.svg"
    if has_favicon:
        icon.write_bytes(b"favicon")
    monkeypatch.setattr(app_module, "INDEX_FILE", index)
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        response = client.get("/japanese-tutor.svg")
        assert response.status_code == (200 if has_favicon else 404)
        if has_favicon:
            assert response.headers["content-type"] == "image/svg+xml"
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
            "stt": True,
        }
        assert client.get("/api/capabilities").status_code == 404
        for path in ("/", "/mine", "/chat", "/tts"):
            assert client.get(path).text == index.read_text()
        assert client.get("/api/missing").status_code == 404


def test_none_mode_serves_core_routes_without_model_features(
    tmp_path, monkeypatch, png
):
    index = tmp_path / "index.html"
    index.write_text("<html>Japanese Tutor</html>")
    (tmp_path / "clip.mp3").write_bytes(b"audio")
    monkeypatch.setattr(app_module, "INDEX_FILE", index)
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path)
    monkeypatch.delenv("LLM_PROVIDER")
    monkeypatch.setattr(app_module.config, "LLM_CONFIG", LLMConfig({}))
    monkeypatch.setattr(
        VoiceProfileRepository,
        "configured",
        lambda: VoiceProfileRepository(tmp_path),
    )
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        assert client.get("/api/system/capabilities").json() == {
            "chat": False,
            "tts": False,
            "stt": False,
        }
        assert client.get("/mine").text == index.read_text()
        for path in (
            "/settings",
            "/settings/profile",
            "/settings/voice-profiles",
            "/settings/anki",
        ):
            assert client.get(path).text == index.read_text()
        assert client.get("/settings/unknown").status_code == 404
        avatar = "/api/speech/learner/avatar"
        assert client.get(f"{avatar}/status").json() == {"has_avatar": False}
        assert client.get(avatar).status_code == 404
        invalid = client.put(avatar, files={"file": ("avatar.png", b"bad")})
        assert invalid.status_code == 400
        saved = client.put(avatar, files={"file": ("avatar.png", png())})
        assert saved.json() == {"has_avatar": True}
        assert client.get(avatar).headers["content-type"] == "image/png"
        assert client.delete(avatar).status_code == 204
        assert client.get(f"{avatar}/status").json() == {"has_avatar": False}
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
        assert client.post("/api/speech/transcribe").status_code == 404


def test_speech_output_does_not_serve_mining_data(tmp_path, monkeypatch):
    for name in ("tts/clip.mp3", "mine/show/show_sub.json", "mine/show/show_0.mp3"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(name.encode())
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path / "tts")
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        assert client.get("/api/speech/output/clip.mp3").content == b"tts/clip.mp3"
        for path in (
            "mine/show/show_sub.json",
            "%2E%2E/mine/show/show_sub.json",
            "..%2Fmine%2Fshow%2Fshow_0.mp3",
        ):
            assert client.get(f"/api/speech/output/{path}").status_code == 404, path


@pytest.mark.parametrize(
    ("llm_provider", "enabled"), [("none", False), ("ollama", True)]
)
def test_speech_recognition_follows_the_llm_mode(
    tmp_path, monkeypatch, llm_provider, enabled
):
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", llm_provider)
    monkeypatch.setattr(app_module.config, "LLM_CONFIG", LLMConfig({}))
    app = FastAPI()
    app_module.register_all_blueprints(app)

    with TestClient(app) as client:
        assert app_module.config.STT_CONFIG.enabled
        assert client.get("/api/system/capabilities").json()["stt"] is enabled
        # 422 means the route exists and is only missing its audio.
        assert client.post("/api/speech/transcribe").status_code == (
            422 if enabled else 404
        )
