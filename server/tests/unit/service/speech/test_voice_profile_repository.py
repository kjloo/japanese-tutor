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
    return VoiceProfileRepository(tmp_path / "voices")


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
            japanese_name="ゆい",
            mood="Calm",
            transcript="Hello",
            upload=WavUpload(b"wav", sentinel.decoded),
        )

    assert repo.index.read_bytes() == previous
    assert not list(repo.root.glob(".*.tmp"))


def test_initialize_ignores_legacy_dataset(repo, tmp_path, wav):
    legacy_root = tmp_path / "legacy"
    legacy_root.mkdir()
    source = legacy_root / "source.wav"
    source.write_bytes(wav())
    entry = {"name": "Yui", "label": "Calm", "text": "Hello", "audio": source.name}
    dataset = legacy_root / "train.jsonl"
    manifest = json.dumps(entry) + "\n"
    dataset.write_text(manifest, encoding="utf-8")

    repo.initialize()

    assert repo.list() == []
    assert json.loads(repo.index.read_text(encoding="utf-8")) == []
    assert dataset.read_text(encoding="utf-8") == manifest
    assert source.read_bytes() == wav()


def test_initialize_preserves_existing_manifest(repo):
    repo.initialize()
    previous = repo.index.read_bytes()

    VoiceProfileRepository(repo.root).initialize()

    assert repo.index.read_bytes() == previous


@pytest.mark.parametrize(
    "names",
    [
        {"name": "Yui"},
        {"japanese_name": "ゆい"},
        {"name": "Yui", "japanese_name": "Yui"},
        {"name": "京子", "japanese_name": "ゆい"},
        {"name": "Yui", "japanese_name": "Yuiゆい"},
    ],
)
def test_incomplete_clone_is_editable_but_unusable_until_repaired(repo, wav, names):
    reference = repo.root / "legacy/mood/reference.wav"
    reference.parent.mkdir(parents=True)
    reference.write_bytes(wav())
    original = reference.with_name("original.wav")
    original.write_bytes(wav())
    repo.index.write_text(
        json.dumps(
            [
                {
                    "id": "legacy",
                    **names,
                    "moods": [
                        {
                            "id": "mood",
                            "mood": "Calm",
                            "transcript": "こんにちは",
                            "original": "legacy/mood/original.wav",
                            "reference": "legacy/mood/reference.wav",
                        }
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    profile = repo.get("legacy")
    assert repo.list() == [profile]
    assert profile.name == names.get("name", "")
    assert profile.japanese_name == names.get("japanese_name", "")
    with pytest.raises(ValueError, match="both an English and a Japanese name"):
        repo.reference(profile.name, "Calm")
    repaired = repo.rename("legacy", "Yui", "結衣")
    assert repaired.moods == profile.moods
    assert repo.reference("Yui", "Calm") == (reference, "こんにちは")
    assert reference.read_bytes() == original.read_bytes() == wav()


@pytest.mark.parametrize("japanese_name", ["きょうこ", "京子", "キョウコ"])
def test_rename_requires_both_names_and_japanese_characters(repo, japanese_name):
    repo.initialize()
    repo.index.write_text(
        '[{"id":"profile","name":"Yui","japanese_name":"ゆい"}]',
        encoding="utf-8",
    )
    for invalid in (None, " ", "Kyoko", "あ" * 101):
        with pytest.raises(ValueError, match="Japanese name"):
            repo.rename("profile", "Changed", invalid)
    with pytest.raises(ValueError, match="English name"):
        repo.rename("profile", " ", japanese_name)
    assert repo.rename("profile", "Yui", japanese_name).japanese_name == japanese_name
    assert repo.get("profile").name == "Yui"


@pytest.mark.parametrize(
    "english",
    [
        "123",
        "京子",
        "Kyoko123",
        "Kyokoあ",
        "Mary-Jane",
        "O'Connor",
        "O’Connor",
        "Dr.Mary",
        "Mary Jane",
        "Kyoko ",
        " Mary",
        "Mary\tJane",
        "Kyoko\n",
        "Kyoko!",
    ],
)
def test_rename_rejects_invalid_english_script(repo, english):
    repo.initialize()
    repo.index.write_text('[{"id":"profile"}]')
    with pytest.raises(ValueError, match="English name"):
        repo.rename("profile", english, "京子")


@pytest.mark.parametrize(
    "japanese",
    [
        "123",
        "Kyokoあ",
        "Ｋｙｏｋｏあ",
        "タロウ・ヤマダ",
        "タロー-ヤマダ",
        "山田 太郎",
        "山田　太郎",
        " 京子",
        "京子\n",
        "山田\t太郎",
        "京子☆",
        "㍿",
        "ー々",
    ],
)
def test_rename_rejects_mixed_or_invalid_japanese_script(repo, japanese):
    repo.initialize()
    repo.index.write_text('[{"id":"profile"}]')
    with pytest.raises(ValueError, match="Japanese name"):
        repo.rename("profile", "Kyoko", japanese)


@pytest.mark.parametrize(
    ("english", "japanese"),
    [
        ("Mary", "さくら"),
        ("Connor", "京子"),
        ("Taro", "タロウヤマダ"),
        ("Taro", "タロー"),
        ("Kyoko", "佐々木"),
        ("Kyoko", "𠮷田"),
    ],
)
def test_rename_allows_normal_names_in_each_script(repo, english, japanese):
    repo.initialize()
    repo.index.write_text('[{"id":"profile"}]')
    profile = repo.rename("profile", english, japanese)
    assert (profile.name, profile.japanese_name) == (english, japanese)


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
