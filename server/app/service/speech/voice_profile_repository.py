import json
import os
import re
from io import BytesIO
from pathlib import Path
from threading import RLock
from typing import BinaryIO
from uuid import uuid4

from pydantic import BaseModel, Field

from app.gateway.s3.local_s3_gateway import LocalS3Gateway
from app.gateway.s3.s3_gateway import S3Gateway
from app.gateway.s3.s3_object_not_found_error import S3ObjectNotFoundError
from app.module import gateway_module
from app.module.tts_module import tts_config
from app.service.speech.avatar import prepare_avatar
from app.service.speech.voice_audio_editor import (
    AudioRecipe,
    VoiceAudioEditor,
    WavUpload,
)

ENGLISH_NAME = re.compile(r"[A-Za-z]{1,100}")
JAPANESE_LETTERS = (
    "\u3041-\u3096\u30a1-\u30fa\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af"
)
JAPANESE_CHARACTER = re.compile(f"[{JAPANESE_LETTERS}]")
JAPANESE_NAME = re.compile(f"[{JAPANESE_LETTERS}ー々]{{1,100}}")
CLONE_NAMES_REQUIRED = (
    "Add both an English and a Japanese name using only letters in the correct "
    "script in Voice Profiles before using this clone."
)
LEARNER_AVATAR_KEY = "_learner/avatar.png"


class VoiceMood(BaseModel):
    id: str
    mood: str
    transcript: str
    recipe: AudioRecipe = Field(default_factory=AudioRecipe)


class VoiceProfile(BaseModel):
    id: str
    name: str = ""
    japanese_name: str = ""
    has_avatar: bool = False
    moods: list[VoiceMood] = Field(default_factory=list)


class StoredMood(VoiceMood):
    original: str
    reference: str


class StoredProfile(VoiceProfile):
    moods: list[StoredMood] = Field(default_factory=list)
    avatar: str | None = None


class ProfileNotFound(LookupError):
    pass


class VoiceProfileRepository:
    _lock = RLock()

    def __init__(self, root: Path, media_gateway: S3Gateway | None = None):
        self.root = root.resolve()
        self.index = self.root / "voices.json"
        self.media_gateway = (
            gateway_module.voice_media_gateway(self.root)
            if media_gateway is None
            else media_gateway
        )

    @classmethod
    def configured(cls) -> "VoiceProfileRepository":
        return cls(tts_config.voices_dir)

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        temp = path.with_name(f".{uuid4().hex}.tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            temp.write_bytes(data)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    @staticmethod
    def _mood(
        profile_id: str, mood_id: str, mood: str, transcript: str, recipe: AudioRecipe
    ) -> StoredMood:
        prefix = f"{profile_id}/{mood_id}"
        return StoredMood(
            id=mood_id,
            mood=mood,
            transcript=transcript,
            recipe=recipe,
            original=f"{prefix}/original.wav",
            reference=f"{prefix}/reference.wav",
        )

    def _persist_audio(
        self, voice_mood: StoredMood, reference: bytes | Path, upload: WavUpload | None
    ) -> None:
        if isinstance(reference, Path):
            reference = reference.read_bytes()
        if upload is not None:
            self.media_gateway.put_object(
                voice_mood.original, upload.data, content_type="audio/wav"
            )
        self.media_gateway.put_object(
            voice_mood.reference, reference, content_type="audio/wav"
        )

    def initialize(self) -> None:
        with self._lock:
            if not self.index.exists():
                self._write_manifest({})

    def _read_manifest(self) -> dict[str, StoredProfile]:
        self.initialize()
        profiles = {
            record["id"]: StoredProfile.model_validate(record)
            for record in json.loads(self.index.read_text(encoding="utf-8"))
        }
        for profile in profiles.values():
            profile.has_avatar = profile.avatar is not None
        return profiles

    def _write_manifest(self, profiles: dict[str, StoredProfile]) -> None:
        records = [
            profile.model_dump(exclude={"has_avatar"}) for profile in profiles.values()
        ]
        self._atomic_write(
            self.index,
            (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        )

    def list(self) -> list[StoredProfile]:
        return sorted(self._read_manifest().values(), key=lambda p: p.name)

    @staticmethod
    def _profile(profiles: dict[str, StoredProfile], profile_id: str) -> StoredProfile:
        profile = profiles.get(profile_id)
        if profile is None:
            raise ProfileNotFound("Voice profile not found.")
        return profile

    def get(self, profile_id: str) -> StoredProfile:
        return self._profile(self._read_manifest(), profile_id)

    def learner_has_avatar(self) -> bool:
        return self.media_gateway.object_exists(LEARNER_AVATAR_KEY)

    def read_avatar(self, profile_id: str | None = None) -> bytes:
        with self._lock:
            if profile_id is None:
                key = LEARNER_AVATAR_KEY
            else:
                profile = self.get(profile_id)
                if not profile.avatar:
                    raise ProfileNotFound("Profile picture not found.")
                key = profile.avatar
            try:
                return self.media_gateway.get_object(key)
            except S3ObjectNotFoundError as exc:
                raise ProfileNotFound("Profile picture not found.") from exc

    def save_profile_avatar(self, profile_id: str, source: BinaryIO) -> VoiceProfile:
        self.get(profile_id)
        data = prepare_avatar(source)
        with self._lock:
            profiles = self._read_manifest()
            profile = self._profile(profiles, profile_id)
            relative = f"{profile.id}/avatar.png"
            self.media_gateway.put_object(relative, data, content_type="image/png")
            if profile.avatar != relative:
                profile.avatar = relative
                self._write_manifest(profiles)
            profile.has_avatar = True
            return profile

    def save_learner_avatar(self, source: BinaryIO) -> None:
        data = prepare_avatar(source)
        with self._lock:
            self.media_gateway.put_object(
                LEARNER_AVATAR_KEY, data, content_type="image/png"
            )

    def delete_avatar(self, profile_id: str | None = None) -> None:
        with self._lock:
            if profile_id is None:
                self.media_gateway.delete_object(LEARNER_AVATAR_KEY)
                return
            profiles = self._read_manifest()
            profile = self._profile(profiles, profile_id)
            if profile.avatar is not None:
                key = profile.avatar
                profile.avatar = None
                self._write_manifest(profiles)
                self.media_gateway.delete_object(key)

    @staticmethod
    def _find_mood(profile: StoredProfile, mood_id: str) -> StoredMood:
        for voice_mood in profile.moods:
            if voice_mood.id == mood_id:
                return voice_mood
        raise ProfileNotFound("Voice mood not found.")

    def get_mood(self, profile_id: str, mood_id: str) -> StoredMood:
        return self._find_mood(self.get(profile_id), mood_id)

    def audio_path(self, voice_mood: StoredMood, original: bool = False) -> Path:
        if not isinstance(self.media_gateway, LocalS3Gateway):
            raise TypeError(
                "The speech sidecar requires locally stored reference audio."
            )
        key = voice_mood.original if original else voice_mood.reference
        try:
            return self.media_gateway.object_path(key)
        except (S3ObjectNotFoundError, ValueError) as exc:
            raise ProfileNotFound("Reference WAV not found.") from exc

    def read_audio(self, voice_mood: StoredMood, original: bool = False) -> bytes:
        key = voice_mood.original if original else voice_mood.reference
        try:
            return self.media_gateway.get_object(key)
        except (S3ObjectNotFoundError, ValueError) as exc:
            raise ProfileNotFound("Reference WAV not found.") from exc

    def audio_source(
        self, voice_mood: StoredMood, original: bool = False
    ) -> bytes | Path:
        if isinstance(self.media_gateway, LocalS3Gateway):
            return self.audio_path(voice_mood, original)
        return self.read_audio(voice_mood, original)

    def prepare_audio(
        self, current: StoredMood | None, recipe: AudioRecipe, upload: WavUpload | None
    ) -> bytes | Path:
        if upload is not None:
            edited = VoiceAudioEditor.render(upload.decoded, recipe)
            return upload.data if edited is None else edited
        if current is None:
            raise ValueError("A reference WAV is required.")
        source = self.audio_source(current, original=True)
        edited = VoiceAudioEditor.render(
            BytesIO(source) if isinstance(source, bytes) else source, recipe
        )
        return source if edited is None else edited

    def reference(self, name: str, mood: str) -> tuple[Path, str]:
        for profile in self.list():
            if profile.name == name:
                try:
                    self._english_name(profile.name)
                    self._japanese_name(profile.japanese_name)
                except ValueError as exc:
                    raise ValueError(CLONE_NAMES_REQUIRED) from exc
                for voice_mood in profile.moods:
                    if voice_mood.mood == mood:
                        return self.audio_path(voice_mood), voice_mood.transcript
        raise ProfileNotFound("Voice profile or mood not found.")

    @staticmethod
    def _required(value: str | None, field: str, limit: int) -> str:
        value = (value or "").strip()
        if not value or len(value) > limit:
            raise ValueError(f"{field} must have between 1 and {limit} characters.")
        return value

    def _unique_name(
        self, name: str | None, profile_id: str, profiles: dict[str, StoredProfile]
    ) -> str:
        name = self._english_name(name)
        if any(p.id != profile_id and p.name == name for p in profiles.values()):
            raise ValueError("That profile name is already in use.")
        return name

    @staticmethod
    def _english_name(value: str | None) -> str:
        if not value or not ENGLISH_NAME.fullmatch(value):
            raise ValueError(
                "English name must be 1–100 Latin letters (A–Z), without spaces or punctuation."
            )
        return value

    @staticmethod
    def _japanese_name(value: str | None) -> str:
        if (
            not value
            or not JAPANESE_NAME.fullmatch(value)
            or not JAPANESE_CHARACTER.search(value)
        ):
            raise ValueError(
                "Japanese name must be 1–100 characters in hiragana, katakana, "
                "or kanji, without spaces or punctuation (e.g. きょうこ or 京子)."
            )
        return value

    def rename(
        self, profile_id: str, name: str | None, japanese_name: str | None = None
    ) -> VoiceProfile:
        with self._lock:
            profiles = self._read_manifest()
            profile = self._profile(profiles, profile_id)
            profile.name = self._unique_name(name, profile.id, profiles)
            profile.japanese_name = self._japanese_name(japanese_name)
            self._write_manifest(profiles)
            return profile

    def save_mood(
        self,
        profile_id: str | None,
        mood_id: str | None,
        *,
        name: str | None = None,
        japanese_name: str | None = None,
        mood: str,
        transcript: str,
        upload: WavUpload | None = None,
        recipe: AudioRecipe | None = None,
    ) -> VoiceProfile:
        with self._lock:
            profiles = self._read_manifest()
            if profile_id is None:
                identifier = uuid4().hex
                profile = StoredProfile(
                    id=identifier,
                    name=self._unique_name(name, identifier, profiles),
                    japanese_name=self._japanese_name(japanese_name),
                )
            else:
                profile = self._profile(profiles, profile_id)
            current = self._find_mood(profile, mood_id) if mood_id is not None else None
            mood = self._required(mood, "Mood", 100)
            transcript = self._required(transcript, "Reference transcript", 10000)
            if any(
                voice_mood.id != mood_id and voice_mood.mood == mood
                for voice_mood in profile.moods
            ):
                raise ValueError("That mood is already in use.")
            if upload is None and current is None:
                raise ValueError("A reference WAV is required.")
            if recipe is None:
                recipe = current.recipe if current and upload is None else AudioRecipe()
            voice_mood = self._mood(
                profile.id, mood_id or uuid4().hex, mood, transcript, recipe
            )
            if upload is not None or (current is not None and recipe != current.recipe):
                reference = self.prepare_audio(current, recipe, upload)
                self._persist_audio(voice_mood, reference, upload)
            if current is None:
                profile.moods.append(voice_mood)
            else:
                profile.moods[profile.moods.index(current)] = voice_mood
            profiles[profile.id] = profile
            self._write_manifest(profiles)
            return profile
