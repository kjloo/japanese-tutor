from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.module import app_module
from app.module.config.llm_config import LLMConfig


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
        assert client.post("/api/llm/voice-description", json={}).status_code == 404
        assert client.post("/api/speech/generate", json={}).status_code == 404
