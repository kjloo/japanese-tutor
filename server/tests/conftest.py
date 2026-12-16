import io

import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app.module.app_module import app, config, register_all_blueprints

register_all_blueprints(app)


@pytest.fixture
def wav():
    def build(samples=None, rate=8000):
        buffer = io.BytesIO()
        sf.write(
            buffer,
            [0.25] * rate if samples is None else samples,
            rate,
            format="WAV",
            subtype="PCM_16",
        )
        return buffer.getvalue()

    return build


@pytest.fixture
def voice_store(tmp_path, monkeypatch):
    monkeypatch.setattr(config.TTS_CONFIG, "voices_dir", tmp_path / "voices")
    monkeypatch.setattr(config.TTS_CONFIG, "legacy_dataset", tmp_path / "train.jsonl")
    monkeypatch.setattr(config.TTS_CONFIG, "reference_root", None)
    return tmp_path / "voices"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("voice-profiles")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config.TTS_CONFIG, "voices_dir", root / "voices")
        patch.setattr(config.TTS_CONFIG, "legacy_dataset", root / "train.jsonl")
        with TestClient(app) as client:
            yield client
