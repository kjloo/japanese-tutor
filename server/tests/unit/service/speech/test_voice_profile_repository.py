import json
import os
from unittest.mock import patch, sentinel

import pytest

from app.service.speech.voice_audio_editor import AudioRecipe, WavUpload
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    StoredMood,
    VoiceProfileRepository,
)


@pytest.fixture
def repo(tmp_path):
    return VoiceProfileRepository(
        tmp_path / "voices", tmp_path / "legacy" / "train.jsonl"
    )


def test_manifest_is_atomic_and_failed_replace_leaves_previous_data(repo):
    repo.initialize()
    previous = repo.index.read_bytes()
    real_replace = os.replace

    def fail_replace(source, target):
        if target != repo.index:
            return real_replace(source, target)
        assert source.parent == target.parent
        assert json.loads(source.read_bytes())[0]["name"] == "Yui"
        assert target.read_bytes() == previous
        raise OSError("replace failed")

    with (
        patch(
            "app.service.speech.voice_profile_repository.VoiceAudioEditor.render",
            return_value=None,
        ),
        patch(
            "app.service.speech.voice_profile_repository.os.replace",
            side_effect=fail_replace,
        ),
        pytest.raises(OSError, match="replace failed"),
    ):
        repo.save_mood(
            None,
            None,
            name="Yui",
            mood="Calm",
            transcript="Hello",
            upload=WavUpload(b"wav", sentinel.decoded),
        )

    assert repo.index.read_bytes() == previous
    assert not list(repo.root.glob(".*.tmp"))


def test_legacy_import_copies_once_without_modifying_source(repo):
    repo.legacy_dataset.parent.mkdir()
    source = repo.legacy_dataset.with_name("source.wav")
    source.write_bytes(b"legacy wav")
    entry = {"name": "Yui", "label": "Calm", "text": "Hello", "audio": source.name}
    original_manifest = json.dumps(entry) + "\n"
    repo.legacy_dataset.write_text(original_manifest, encoding="utf-8")

    with patch(
        "app.service.speech.voice_profile_repository.VoiceAudioEditor.read_upload",
        side_effect=lambda _, file: WavUpload(file.read(), sentinel.decoded),
    ) as read:
        repo.initialize()
        (profile,) = repo.list()
        (voice_mood,) = profile.moods
        assert (profile.name, voice_mood.mood, voice_mood.transcript) == (
            "Yui",
            "Calm",
            "Hello",
        )
        for path in (voice_mood.original, voice_mood.reference):
            assert path.startswith(f"{profile.id}/{voice_mood.id}/")
            assert (repo.root / path).read_bytes() == b"legacy wav"
        repo.rename(profile.id, "Renamed")
        VoiceProfileRepository(repo.root, repo.legacy_dataset).initialize()
        assert read.call_count == 1

    assert repo.get(profile.id).name == "Renamed"
    assert repo.legacy_dataset.read_text(encoding="utf-8") == original_manifest
    assert source.read_bytes() == b"legacy wav"


def test_reads_existing_manifests_with_the_older_samples_key(repo):
    repo.initialize()
    repo.index.write_text(
        json.dumps(
            [
                {
                    "id": "yui",
                    "name": "Yui",
                    "samples": [
                        {
                            "id": "calm",
                            "mood": "Calm",
                            "transcript": "Hello",
                            "original": "yui/calm/original.wav",
                            "reference": "yui/calm/reference.wav",
                        }
                    ],
                }
            ]
        )
    )

    assert repo.get_mood("yui", "calm").transcript == "Hello"
    repo.rename("yui", "Renamed")
    assert json.loads(repo.index.read_text())[0]["moods"][0]["id"] == "calm"


@pytest.mark.parametrize("escape", ["traversal", "absolute", "symlink"])
def test_audio_path_rejects_paths_outside_voice_root(repo, escape):
    repo.root.mkdir()
    outside = repo.root.parent / "outside.wav"
    outside.write_bytes(b"outside")
    link = repo.root / "link.wav"
    link.symlink_to(outside)
    path = {
        "traversal": "../outside.wav",
        "absolute": str(outside),
        "symlink": link.name,
    }[escape]
    voice_mood = StoredMood(
        id="voice_mood",
        mood="Calm",
        transcript="Hello",
        recipe=AudioRecipe(),
        original=path,
        reference=path,
    )

    with pytest.raises(ProfileNotFound, match="Reference WAV not found"):
        repo.audio_path(voice_mood)
    with pytest.raises(ProfileNotFound, match="Reference WAV not found"):
        repo.audio_path(voice_mood, original=True)


def test_legacy_import_does_not_read_outside_dataset(repo):
    repo.legacy_dataset.parent.mkdir()
    repo.legacy_dataset.with_name("outside.wav").symlink_to(
        repo.root.parent / "outside.wav"
    )
    (repo.root.parent / "outside.wav").write_bytes(b"outside")
    record = {"name": "Yui", "label": "Calm", "audio": "outside.wav", "text": "Hello"}
    repo.legacy_dataset.write_text(json.dumps(record), encoding="utf-8")

    with patch(
        "app.service.speech.voice_profile_repository.VoiceAudioEditor.read_upload"
    ) as read:
        repo.initialize()

    read.assert_not_called()
    assert repo.list() == []
