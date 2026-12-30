import json
from unittest.mock import patch, sentinel

import pytest

from app.service.speech.voice_audio_editor import AudioRecipe, WavUpload
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    StoredMood,
    StoredProfile,
    VoiceProfileRepository,
)
from tests.fakes.fake_voice_profile_gateway import FakeVoiceProfileGateway


@pytest.fixture
def repo(tmp_path):
    return VoiceProfileRepository(
        tmp_path / "voices", profile_gateway=FakeVoiceProfileGateway()
    )


def test_failed_profile_save_leaves_previous_metadata(repo):
    previous = StoredProfile(id="existing", name="Aya")
    repo.profile_gateway.save_profile(previous)
    with (
        patch(
            "app.service.speech.voice_profile_repository.VoiceAudioEditor.render",
            return_value=None,
        ),
        patch(
            "tests.fakes.fake_voice_profile_gateway.FakeVoiceProfileGateway.save_profile",
            side_effect=OSError("save failed"),
        ),
        pytest.raises(OSError, match="save failed"),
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

    assert repo.list() == [previous]
    assert not list(repo.root.glob(".*.tmp"))


def test_repository_ignores_legacy_dataset(repo, tmp_path, wav):
    legacy_root = tmp_path / "legacy"
    legacy_root.mkdir()
    source = legacy_root / "source.wav"
    source.write_bytes(wav())
    entry = {"name": "Yui", "label": "Calm", "text": "Hello", "audio": source.name}
    dataset = legacy_root / "train.jsonl"
    manifest = json.dumps(entry) + "\n"
    dataset.write_text(manifest, encoding="utf-8")

    assert repo.list() == []
    assert not (repo.root / "voices.json").exists()
    assert dataset.read_text(encoding="utf-8") == manifest
    assert source.read_bytes() == wav()


def test_repository_preserves_existing_manifest(repo):
    repo.root.mkdir()
    manifest = repo.root / "voices.json"
    manifest.write_bytes(b'[{"id":"legacy"}]')
    repo.profile_gateway.save_profile(StoredProfile(id="current", name="Yui"))
    assert [profile.id for profile in repo.list()] == ["current"]
    assert manifest.read_bytes() == b'[{"id":"legacy"}]'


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
    repo.profile_gateway.save_profile(
        StoredProfile.model_validate(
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
        )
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
    repo.profile_gateway.save_profile(
        StoredProfile(id="profile", name="Yui", japanese_name="ゆい")
    )
    for invalid in (None, " ", "Kyoko", "あ" * 101):
        with pytest.raises(ValueError, match="Japanese name"):
            repo.rename("profile", "Changed", invalid)
    with pytest.raises(ValueError, match="English name"):
        repo.rename("profile", " ", japanese_name)
    assert repo.rename("profile", "Yui", japanese_name).japanese_name == japanese_name
    assert repo.get("profile").name == "Yui"


def test_reference_and_name_checks_do_not_list_all_profiles(repo, monkeypatch):
    reference = repo.root / "profile/mood/reference.wav"
    reference.parent.mkdir(parents=True)
    reference.write_bytes(b"wav")
    profile = StoredProfile(
        id="profile",
        name="Yui",
        japanese_name="ゆい",
        moods=[
            StoredMood(
                id="mood",
                mood="Calm",
                transcript="こんにちは",
                original="profile/mood/original.wav",
                reference="profile/mood/reference.wav",
            )
        ],
    )
    repo.profile_gateway.save_profile(profile)
    repo.profile_gateway.save_profile(StoredProfile(id="other", name="Aya"))

    def unexpected_list():
        pytest.fail("Name lookups must not list profiles")

    monkeypatch.setattr(repo.profile_gateway, "list_profiles", unexpected_list)
    assert repo.reference("Yui", "Calm") == (reference, "こんにちは")
    for name, mood in (("Unknown", "Calm"), ("Yui", "Unknown")):
        with pytest.raises(ProfileNotFound, match="Voice profile or mood not found"):
            repo.reference(name, mood)

    with pytest.raises(ValueError, match="already in use"):
        repo.rename("profile", "Aya", "ゆい")
    assert repo.rename("profile", "Yui", "結衣").japanese_name == "結衣"
    assert repo.rename("profile", "Kyoko", "京子").name == "Kyoko"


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
    repo.profile_gateway.save_profile(StoredProfile(id="profile"))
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
    repo.profile_gateway.save_profile(StoredProfile(id="profile"))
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
    repo.profile_gateway.save_profile(StoredProfile(id="profile"))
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
