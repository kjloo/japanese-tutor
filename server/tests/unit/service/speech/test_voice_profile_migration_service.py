import json

import pytest

from app.model.speech.stored_profile import StoredProfile
from app.service.speech.voice_profile_migration_service import (
    VoiceProfileMigrationService,
)
from tests.fakes.fake_s3_gateway import FakeS3Gateway
from tests.fakes.fake_voice_profile_gateway import FakeVoiceProfileGateway


@pytest.fixture
def legacy_profile(tmp_path, wav, png):
    identifier = "legacy"
    record = {
        "id": identifier,
        "name": "Yui",
        "avatar": "legacy/avatar.png",
        "moods": [
            {
                "id": "calm",
                "mood": "Calm",
                "transcript": "こんにちは",
                "original": "legacy/calm/original.wav",
                "reference": "legacy/calm/reference.wav",
            }
        ],
    }
    media = {
        record["avatar"]: png(),
        record["moods"][0]["original"]: wav(),
        record["moods"][0]["reference"]: wav(),
    }
    for key, data in media.items():
        target = tmp_path / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (tmp_path / "voices.json").write_text(json.dumps([record]), encoding="utf-8")
    return record, media


@pytest.fixture
def migration():
    return VoiceProfileMigrationService(FakeVoiceProfileGateway(), FakeS3Gateway())


def test_migrates_and_reruns_idempotently(tmp_path, legacy_profile, migration):
    record, media = legacy_profile
    manifest = tmp_path / "voices.json"
    initial = manifest.read_bytes()
    migration.media_gateway.put_object(record["avatar"], media[record["avatar"]])
    (tmp_path / record["avatar"]).unlink()

    result = migration.migrate_from_directory(tmp_path)
    assert (result.created, result.skipped) == (1, 0)
    assert not result.errors
    assert result.uploaded == 2
    assert migration.media_gateway.objects == media
    stored = migration.profile_gateway.get_profile(record["id"])
    assert stored.name == record["name"] and stored.has_avatar
    assert stored.avatar == record["avatar"]
    assert stored.moods[0].reference == record["moods"][0]["reference"]
    assert manifest.read_bytes() == initial

    result = migration.migrate_from_directory(tmp_path)
    assert (result.created, result.skipped, result.uploaded) == (0, 1, 0)
    assert not result.errors

    record["japanese_name"] = "結衣"
    record["avatar"] = "legacy/missing.png"
    manifest.write_text(json.dumps([record]), encoding="utf-8")
    result = migration.migrate_from_directory(tmp_path)
    assert (result.created, result.skipped, result.uploaded) == (0, 1, 0)
    assert not result.errors
    assert migration.profile_gateway.get_profile(record["id"]) == stored
    assert migration.media_gateway.objects == media


def test_dry_run_has_no_writes(tmp_path, legacy_profile, migration):
    result = migration.migrate_from_directory(tmp_path, dry_run=True)
    assert (result.created, result.uploaded) == (1, 3)
    assert not result.errors
    assert migration.media_gateway.objects == {}
    assert migration.profile_gateway.list_profiles() == []


@pytest.mark.parametrize("manifest", [None, "[]"])
def test_nothing_to_migrate(tmp_path, migration, manifest):
    if manifest is not None:
        (tmp_path / "voices.json").write_text(manifest, encoding="utf-8")
    result = migration.migrate_from_directory(tmp_path)
    assert (result.created, result.skipped, result.uploaded) == (0, 0, 0)
    assert not result.errors


@pytest.mark.parametrize("invalid_key", [None, "../outside.png"])
def test_missing_or_unsafe_media_prevents_profile_import(
    tmp_path, legacy_profile, migration, invalid_key
):
    record, _ = legacy_profile
    (tmp_path / record["avatar"]).unlink()
    if invalid_key:
        record["avatar"] = invalid_key
        (tmp_path / "voices.json").write_text(json.dumps([record]), encoding="utf-8")
    result = migration.migrate_from_directory(tmp_path)
    assert len(result.errors) == 1
    assert record["avatar"] in result.errors[0]
    assert migration.profile_gateway.list_profiles() == []
    assert migration.media_gateway.objects == {}


def test_malformed_manifest_is_reported(tmp_path, migration):
    (tmp_path / "voices.json").write_text("{}", encoding="utf-8")
    result = migration.migrate_from_directory(tmp_path)
    assert result.errors
    assert migration.profile_gateway.list_profiles() == []


def test_name_conflict_does_not_overwrite_or_upload(
    tmp_path, legacy_profile, migration
):
    record, _ = legacy_profile
    existing = StoredProfile(id="other-id", name=record["name"])
    migration.profile_gateway.save_profile(existing)

    for dry_run in (True, False):
        result = migration.migrate_from_directory(tmp_path, dry_run=dry_run)
        assert "belongs to a different ID" in result.errors[0]
        assert migration.profile_gateway.list_profiles() == [existing]
        assert migration.media_gateway.objects == {}
