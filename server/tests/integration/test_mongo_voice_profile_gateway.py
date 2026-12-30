import json
from io import BytesIO

import pytest

from app.gateway.s3.local_s3_gateway import LocalS3Gateway
from app.gateway.speech.mongo_voice_profile_gateway import MongoVoiceProfileGateway
from app.gateway.speech.voice_profile_name_conflict import VoiceProfileNameConflict
from app.model.speech.voice_profile_document import VoiceProfileDocument
from app.service.speech.voice_audio_editor import AudioRecipe
from app.service.speech.voice_profile_migration_service import (
    VoiceProfileMigrationService,
)
from app.service.speech.voice_profile_repository import (
    StoredProfile,
    VoiceProfileRepository,
)
from tests.fakes.fake_s3_gateway import FakeS3Gateway


@pytest.fixture
def gateway(mongo_test):
    VoiceProfileDocument.drop_collection()
    yield MongoVoiceProfileGateway()
    VoiceProfileDocument.drop_collection()


def test_voice_profile_gateway_crud(gateway):
    assert gateway.list_profiles() == []
    assert gateway.get_profile("new") is None
    assert gateway.get_profile_by_name("Yui") is None
    profile = StoredProfile(id="new", name="Yui", japanese_name="ゆい")
    assert gateway.save_profile(profile) == profile
    assert gateway.get_profile(profile.id) == profile
    assert gateway.get_profile_by_name("Yui") == profile
    assert gateway.get_profile_by_name("yui") is None
    with pytest.raises(VoiceProfileNameConflict):
        gateway.save_profile(StoredProfile(id="duplicate", name="Yui"))
    assert gateway.list_profiles() == [profile]
    profile.name = "Renamed"
    assert gateway.save_profile(profile) == profile
    assert gateway.list_profiles() == [profile]
    assert gateway.get_profile_by_name("Yui") is None
    assert gateway.get_profile_by_name("Renamed") == profile
    gateway.delete_profile(profile.id)
    gateway.delete_profile(profile.id)
    assert gateway.list_profiles() == []
    assert gateway.get_profile_by_name("Renamed") is None


def test_migration_and_repository_share_mongo_media_references(
    gateway, tmp_path, wav, png
):
    media = FakeS3Gateway()
    avatar_key = "legacy/avatar.png"
    audio_key = "legacy/old-reference.wav"
    original_key = "legacy/old-original.wav"
    media.put_object(audio_key, wav())
    media.put_object(original_key, wav())
    manifest = [
        {
            "id": "legacy",
            "avatar": avatar_key,
            "moods": [
                {
                    "id": "calm",
                    "mood": "Calm",
                    "transcript": "こんにちは",
                    "original": original_key,
                    "reference": audio_key,
                    "recipe": {"gain_db": -2},
                }
            ],
        }
    ]
    (tmp_path / "legacy").mkdir()
    (tmp_path / avatar_key).write_bytes(png())
    (tmp_path / "voices.json").write_text(json.dumps(manifest), encoding="utf-8")

    result = VoiceProfileMigrationService(gateway, media).migrate_from_directory(
        tmp_path
    )
    assert (result.created, result.uploaded, result.errors) == (1, 1, [])
    repo = VoiceProfileRepository(tmp_path, media, MongoVoiceProfileGateway())
    profile = repo.get("legacy")
    assert profile.name == "" and profile.has_avatar
    assert repo.read_avatar(profile.id) == png()
    assert repo.read_audio(profile.moods[0]) == wav()
    renamed = repo.rename(profile.id, "Yui", "結衣")
    assert renamed.moods == profile.moods
    updated = repo.save_mood(profile.id, "calm", mood="Soft", transcript="こんにちは")
    assert updated.moods[0].reference == audio_key
    assert updated.moods[0].recipe.gain_db == -2
    repo.delete_avatar(profile.id)
    assert not media.object_exists(avatar_key)
    assert gateway.get_profile(profile.id).avatar is None
    repo.save_profile_avatar(profile.id, BytesIO(png()))
    assert gateway.get_profile(profile.id).avatar == avatar_key


def test_dry_run_does_not_create_mongo_collection(gateway, tmp_path):
    (tmp_path / "voices.json").write_text('[{"id":"legacy","name":"Yui"}]')
    result = VoiceProfileMigrationService(
        gateway, FakeS3Gateway()
    ).migrate_from_directory(tmp_path, dry_run=True)
    assert (result.created, result.errors) == (1, [])
    assert (
        "voice_profiles" not in VoiceProfileDocument._get_db().list_collection_names()
    )


def test_migration_reruns_preserve_edits_and_local_media(gateway, tmp_path, wav, png):
    source = tmp_path / "source"
    media = LocalS3Gateway(tmp_path / "destination")
    profile_id = "legacy"
    mood_id = "calm"
    mood_root = source / profile_id / mood_id
    mood_root.mkdir(parents=True)
    original = wav()
    avatar = png()
    (mood_root / "original.wav").write_bytes(original)
    (mood_root / "reference.wav").write_bytes(original)
    (mood_root.parent / "avatar.png").write_bytes(avatar)
    manifest = source / "voices.json"
    manifest.write_text(
        json.dumps(
            [
                {
                    "id": profile_id,
                    "name": "Yui",
                    "japanese_name": "ゆい",
                    "avatar": f"{profile_id}/avatar.png",
                    "moods": [
                        {
                            "id": mood_id,
                            "mood": "Calm",
                            "transcript": "Old line",
                            "original": f"{profile_id}/{mood_id}/original.wav",
                            "reference": f"{profile_id}/{mood_id}/reference.wav",
                        }
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    migration = VoiceProfileMigrationService(gateway, media)
    result = migration.migrate_from_directory(source)
    assert (result.created, result.skipped, result.uploaded, result.errors) == (
        1,
        0,
        3,
        [],
    )

    repo = VoiceProfileRepository(media.root, media, MongoVoiceProfileGateway())
    result = migration.migrate_from_directory(source)
    assert (result.created, result.skipped, result.uploaded, result.errors) == (
        0,
        1,
        0,
        [],
    )
    mood = repo.get_mood(profile_id, mood_id)
    assert repo.read_audio(mood, original=True) == repo.read_audio(mood) == original
    assert repo.read_avatar(profile_id) == avatar

    repo.rename(profile_id, "Aya", "あや")
    recipe = AudioRecipe(gain_db=-6)
    repo.save_mood(
        profile_id, mood_id, mood="Soft", transcript="New line", recipe=recipe
    )
    updated = repo.save_profile_avatar(profile_id, BytesIO(png(width=12, height=8)))
    current_avatar = repo.read_avatar(profile_id)
    current_reference = repo.read_audio(updated.moods[0])
    assert current_avatar != avatar
    assert current_reference != original

    result = migration.migrate_from_directory(source)
    assert (result.created, result.skipped, result.uploaded, result.errors) == (
        0,
        1,
        0,
        [],
    )
    profile = repo.get(profile_id)
    assert profile == updated
    assert (profile.name, profile.japanese_name) == ("Aya", "あや")
    assert (profile.moods[0].transcript, profile.moods[0].recipe) == (
        "New line",
        recipe,
    )
    assert repo.read_audio(profile.moods[0], original=True) == original
    assert repo.read_audio(profile.moods[0]) == current_reference
    assert repo.read_avatar(profile_id) == current_avatar
