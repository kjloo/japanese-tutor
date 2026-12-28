import re
from io import BytesIO
from pathlib import Path
from threading import RLock
from typing import BinaryIO
from uuid import uuid4

from app.gateway.s3.local_s3_gateway import LocalS3Gateway
from app.gateway.s3.s3_gateway import S3Gateway
from app.gateway.s3.s3_object_not_found_error import S3ObjectNotFoundError
from app.gateway.speech.voice_profile_gateway import VoiceProfileGateway
from app.model.speech.stored_mood import StoredMood
from app.model.speech.stored_profile import StoredProfile
from app.model.speech.voice_mood import VoiceMood
from app.model.speech.voice_profile import VoiceProfile
from app.module import gateway_module
from app.module.tts_module import tts_config
from app.service.speech.avatar import prepare_avatar
from app.service.speech.voice_audio_editor import (
    AudioRecipe,
    VoiceAudioEditor,
    WavUpload,
)

__all__ = [
    "CLONE_NAMES_REQUIRED",
    "ProfileNotFound",
    "StoredMood",
    "StoredProfile",
    "VoiceMood",
    "VoiceProfile",
    "VoiceProfileRepository",
]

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


class ProfileNotFound(LookupError):
    pass


class VoiceProfileRepository:
    _lock = RLock()

    def __init__(
        self,
        root: Path,
        media_gateway: S3Gateway | None = None,
        profile_gateway: VoiceProfileGateway | None = None,
    ):
        self.root = root.resolve()
        self.profile_gateway = (
            gateway_module.voice_profile_gateway
            if profile_gateway is None
            else profile_gateway
        )
        self.media_gateway = (
            gateway_module.voice_media_gateway(self.root)
            if media_gateway is None
            else media_gateway
        )

    @classmethod
    def configured(cls) -> "VoiceProfileRepository":
        return cls(tts_config.voices_dir)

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

    def list(self) -> list[StoredProfile]:
        return sorted(self.profile_gateway.list_profiles(), key=lambda p: p.name)

    def get(self, profile_id: str) -> StoredProfile:
        profile = self.profile_gateway.get_profile(profile_id)
        if profile is None:
            raise ProfileNotFound("Voice profile not found.")
        return profile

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
            profile = self.get(profile_id)
            relative = profile.avatar or f"{profile.id}/avatar.png"
            self.media_gateway.put_object(relative, data, content_type="image/png")
            if not profile.avatar:
                profile.avatar = relative
                return self.profile_gateway.save_profile(profile)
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
            profile = self.get(profile_id)
            if profile.avatar is not None:
                key = profile.avatar
                profile.avatar = None
                self.profile_gateway.save_profile(profile)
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

    def _unique_name(self, name: str | None, profile_id: str) -> str:
        name = self._english_name(name)
        if any(
            p.id != profile_id and p.name == name
            for p in self.profile_gateway.list_profiles()
        ):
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
            profile = self.get(profile_id)
            profile.name = self._unique_name(name, profile.id)
            profile.japanese_name = self._japanese_name(japanese_name)
            return self.profile_gateway.save_profile(profile)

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
            if profile_id is None:
                identifier = uuid4().hex
                profile = StoredProfile(
                    id=identifier,
                    name=self._unique_name(name, identifier),
                    japanese_name=self._japanese_name(japanese_name),
                )
            else:
                profile = self.get(profile_id)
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
            voice_mood = (
                self._mood(profile.id, uuid4().hex, mood, transcript, recipe)
                if current is None
                else current.model_copy(
                    update={"mood": mood, "transcript": transcript, "recipe": recipe}
                )
            )
            if upload is not None or (current is not None and recipe != current.recipe):
                reference = self.prepare_audio(current, recipe, upload)
                self._persist_audio(voice_mood, reference, upload)
            if current is None:
                profile.moods.append(voice_mood)
            else:
                profile.moods[profile.moods.index(current)] = voice_mood
            return self.profile_gateway.save_profile(profile)
