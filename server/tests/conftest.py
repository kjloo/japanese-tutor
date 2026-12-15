import pytest
from fastapi.testclient import TestClient

from app.module.app_module import app, config, register_all_blueprints

register_all_blueprints(app)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    root = tmp_path_factory.mktemp("voice-profiles")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(config.TTS_CONFIG, "voices_dir", root / "voices")
        patch.setattr(config.TTS_CONFIG, "legacy_dataset", root / "train.jsonl")
        with TestClient(app) as client:
            yield client
