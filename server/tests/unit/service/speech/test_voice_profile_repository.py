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


def _write_legacy(repo, *entries):
    repo.legacy_dataset.parent.mkdir(exist_ok=True)
    for entry in entries:
        repo.legacy_dataset.with_name(entry["audio"]).write_bytes(
            entry["audio"].encode()
        )
    text = "".join(json.dumps(entry) + "\n" for entry in entries)
    repo.legacy_dataset.write_text(text, encoding="utf-8")
    return text


def test_import_legacy_adds_only_missing_moods_and_is_idempotent(repo):
    calm = {"name": "Yui", "label": "Calm", "text": "Hello", "audio": "calm.wav"}
    happy = {"name": "Yui", "label": "Happy", "text": "Yay", "audio": "happy.wav"}
    ken = {"name": "Ken", "label": "Calm", "text": "Hi", "audio": "ken.wav"}
    mina = {"name": "Mina", "label": "Calm", "text": "Hey", "audio": "mina.wav"}
    _write_legacy(repo, calm)

    with patch(
        "app.service.speech.voice_profile_repository.VoiceAudioEditor.read_upload",
        side_effect=lambda _, file: WavUpload(file.read(), sentinel.decoded),
    ) as read:
        repo.initialize()
        (yui,) = repo.list()
        repo.rename(yui.id, "Yui Renamed")
        repo.save_mood(yui.id, yui.moods[0].id, mood="Soft", transcript="Hello edited")
        with patch(
            "app.service.speech.voice_profile_repository.VoiceAudioEditor.render",
            return_value=None,
        ):
            mina_id = repo.save_mood(
                None,
                None,
                name="Mina",
                mood="Calm",
                transcript="Mine",
                upload=WavUpload(b"mine", sentinel.decoded),
            ).id
        legacy = _write_legacy(repo, calm, happy, ken, mina)

        assert repo.import_legacy() == 2
        assert repo.import_legacy() == 0
        assert read.call_count == 3

    profiles = {profile.name: profile for profile in repo.list()}
    assert sorted(profiles) == ["Ken", "Mina", "Yui Renamed"]
    assert [m.mood for m in profiles["Yui Renamed"].moods] == ["Soft", "Happy"]
    assert profiles["Yui Renamed"].moods[0].transcript == "Hello edited"
    assert profiles["Mina"].id == mina_id
    assert [m.transcript for m in profiles["Mina"].moods] == ["Mine"]
    happy_mood = profiles["Yui Renamed"].moods[1]
    assert (repo.root / happy_mood.reference).read_bytes() == b"happy.wav"
    assert repo.legacy_dataset.read_text(encoding="utf-8") == legacy


def test_import_legacy_without_manifest_creates_it(repo):
    _write_legacy(repo, {"name": "Yui", "label": "Calm", "audio": "calm.wav"})

    with patch(
        "app.service.speech.voice_profile_repository.VoiceAudioEditor.read_upload",
        side_effect=lambda _, file: WavUpload(file.read(), sentinel.decoded),
    ):
        assert repo.import_legacy() == 1

    assert [profile.name for profile in repo.list()] == ["Yui"]
