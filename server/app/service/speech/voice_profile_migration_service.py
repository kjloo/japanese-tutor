import json
from pathlib import Path

from app.gateway.s3.local_s3_gateway import LocalS3Gateway
from app.gateway.s3.s3_gateway import S3Gateway
from app.gateway.s3.s3_object_not_found_error import S3ObjectNotFoundError
from app.gateway.speech.voice_profile_gateway import VoiceProfileGateway
from app.gateway.speech.voice_profile_name_conflict import VoiceProfileNameConflict
from app.model.speech.stored_profile import StoredProfile
from app.module.logging_module import logger
from app.service.speech.voice_profile_migration_result import (
    VoiceProfileMigrationResult,
)


class VoiceProfileMigrationService:
    def __init__(self, profile_gateway: VoiceProfileGateway, media_gateway: S3Gateway):
        self.profile_gateway = profile_gateway
        self.media_gateway = media_gateway

    @staticmethod
    def _record_error(result: VoiceProfileMigrationResult, message: str) -> None:
        result.errors.append(message)
        logger.error("%s", message)

    def _pending_media(
        self, profile: StoredProfile, source: LocalS3Gateway
    ) -> dict[str, str]:
        media = {
            key: "audio/wav"
            for mood in profile.moods
            for key in (mood.original, mood.reference)
        }
        if profile.avatar is not None:
            media[profile.avatar] = "image/png"
        pending = {}
        for key, content_type in media.items():
            if "\\" in key or any(part in ("", ".", "..") for part in key.split("/")):
                raise ValueError(f"Invalid media key: {key!r}.")
            if not self.media_gateway.object_exists(key):
                if not source.object_exists(key):
                    raise ValueError(f"Referenced media not found: {key!r}.")
                pending[key] = content_type
        return pending

    def migrate_from_directory(
        self, source_dir: Path, *, dry_run: bool = False
    ) -> VoiceProfileMigrationResult:
        result = VoiceProfileMigrationResult()
        source = LocalS3Gateway(source_dir)
        manifest = source.root / "voices.json"
        try:
            records = json.loads(manifest.read_text(encoding="utf-8"))
        except FileNotFoundError:
            logger.info("No legacy voice profile manifest at %s.", manifest)
            return result
        except (OSError, ValueError) as exc:
            self._record_error(result, f"Could not read {manifest}: {exc}")
            return result
        if not isinstance(records, list):
            self._record_error(
                result, f"{manifest} must contain a list of voice profiles."
            )
            return result
        if not records:
            return result

        logger.info(
            "Checking %d legacy voice profiles from %s.", len(records), manifest
        )
        profiles = self.profile_gateway.list_profiles()
        existing_ids = {profile.id for profile in profiles}
        names = {profile.name: profile.id for profile in profiles if profile.name}
        seen_ids: set[str] = set()
        planned_media: set[str] = set()
        for index, record in enumerate(records, start=1):
            try:
                profile = StoredProfile.model_validate(record)
                if not profile.id or profile.id in seen_ids:
                    raise ValueError(
                        f"Missing or duplicate profile ID: {profile.id!r}."
                    )
                seen_ids.add(profile.id)
                if profile.id in existing_ids:
                    result.skipped += 1
                    continue
                profile.has_avatar = profile.avatar is not None
                if profile.name and names.get(profile.name, profile.id) != profile.id:
                    raise VoiceProfileNameConflict(
                        f"Voice profile name {profile.name!r} belongs to a different ID."
                    )
                for key, content_type in self._pending_media(profile, source).items():
                    if key not in planned_media:
                        if not dry_run:
                            self.media_gateway.put_object(
                                key, source.get_object(key), content_type=content_type
                            )
                        planned_media.add(key)
                        result.uploaded += 1

                if not dry_run:
                    self.profile_gateway.save_profile(profile)
                result.created += 1
                if profile.name:
                    names[profile.name] = profile.id
                logger.info(
                    "%s voice profile %s.",
                    "Would import" if dry_run else "Imported",
                    profile.id,
                )
            except (OSError, S3ObjectNotFoundError, ValueError) as exc:
                self._record_error(result, f"Profile record {index}: {exc}")
        return result
