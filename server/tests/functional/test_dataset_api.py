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


def test_list_voice_profiles_returns_migrated_moods(client, dataset):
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

    response = client.get("/api/speech/profiles")

    assert response.status_code == 200
    assert {
        profile["name"]: sorted(mood["mood"] for mood in profile["moods"])
        for profile in response.json()
    } == {"Ken": ["calm"], "Yui": ["calm", "happy"]}


def test_voice_profiles_without_dataset_is_empty(client, dataset):
    response = client.get("/api/speech/profiles")

    assert response.status_code == 200
    assert response.json() == []
