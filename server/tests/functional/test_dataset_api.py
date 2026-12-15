"""Functional tests for listing the migrated reference voices."""

import json
import wave

import pytest

from app.service.speech.voice_profile_repository import (
    VoiceProfileRepository,
    tts_config,
)


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    jsonl = tmp_path / "train.jsonl"
    monkeypatch.setattr(tts_config, "legacy_dataset", jsonl)
    monkeypatch.setattr(tts_config, "voices_dir", tmp_path / "voices")
    return jsonl


def test_get_characters_returns_names_with_refs(client, dataset):
    entries = [
        {"name": "Yui", "label": "happy", "audio": "yui_happy.wav"},
        {"name": "Yui", "label": "calm", "audio": "yui_calm.wav"},
        {"name": "Ken", "label": "calm", "audio": "ken_calm.wav"},
    ]
    dataset.write_text("\n".join(json.dumps(e) for e in entries) + "\n")
    for entry in entries:
        with wave.open(str(dataset.parent / entry["audio"]), "wb") as handle:
            handle.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            handle.writeframes(b"\x00\x00")
    VoiceProfileRepository.configured().initialize()

    response = client.get("/api/speech/characters")

    assert response.status_code == 200
    assert response.json() == {
        "characters": [
            {"name": "Ken", "refs": ["calm"]},
            {"name": "Yui", "refs": ["calm", "happy"]},
        ]
    }


def test_get_characters_without_dataset_is_empty(client, dataset):
    response = client.get("/api/speech/characters")

    assert response.status_code == 200
    assert response.json() == {"characters": []}
