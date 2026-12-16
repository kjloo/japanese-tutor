import json
import os
from collections.abc import Iterator
from pathlib import Path
from threading import RLock
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import BaseModel, Field

from app.module.logging_module import logger
from app.module.tts_module import tts_config
from app.service.speech.voice_audio_editor import (
    AudioRecipe,
    VoiceAudioEditor,
    WavUpload,
)

LEGACY_ERRORS = (KeyError, AttributeError, TypeError, ValueError, OSError)


class VoiceMood(BaseModel):
    id: str
    mood: str
    transcript: str
    recipe: AudioRecipe = Field(default_factory=AudioRecipe)


class VoiceProfile(BaseModel):
    id: str
    name: str
    moods: list[VoiceMood] = Field(default_factory=list)


class StoredMood(VoiceMood):
    original: str
    reference: str


class StoredProfile(VoiceProfile):
    moods: list[StoredMood] = Field(default_factory=list)


class ProfileNotFound(LookupError):
    pass


class VoiceProfileRepository:
    _lock = RLock()

    def __init__(self, root: Path, legacy_dataset: Path):
        self.root = root.resolve()
        self.legacy_dataset = legacy_dataset
        self.index = self.root / "voices.json"

    @classmethod
    def configured(cls) -> "VoiceProfileRepository":
        return cls(tts_config.voices_dir, tts_config.legacy_dataset)

    @staticmethod
    def _legacy_id(*names: str) -> str:
        return uuid5(NAMESPACE_URL, json.dumps(names)).hex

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

    @staticmethod
    def _resolve_path(root: Path, relative: str) -> Path:
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Reference path is outside its configured directory.")
        return path

    def _persist_audio(
        self, voice_mood: StoredMood, reference: bytes | Path, upload: WavUpload | None
    ) -> None:
        if isinstance(reference, Path):
            reference = reference.read_bytes()
        if upload is not None:
            self._atomic_write(self.root / voice_mood.original, upload.data)
        self._atomic_write(self.root / voice_mood.reference, reference)

    def _legacy_moods(self) -> Iterator[tuple[int, str, str, str, Path]]:
        if not self.legacy_dataset.is_file():
            return
        legacy_root = self.legacy_dataset.parent.resolve()
        with self.legacy_dataset.open(encoding="utf-8") as manifest:
            for number, line in enumerate(manifest, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    name, mood = row["name"], row["label"]
                    transcript = row.get("text", "")
                    if (
                        not all(
                            isinstance(value, str) for value in (name, mood, transcript)
                        )
                        or not name
                        or not mood
                    ):
                        raise ValueError("Invalid voice metadata.")
                    path = self._resolve_path(legacy_root, row["audio"])
                except LEGACY_ERRORS as exc:
                    logger.warning("Skipping legacy voice on line %d: %s", number, exc)
                    continue
                yield number, name, mood, transcript, path

    def _merge_legacy(self, profiles: dict[str, StoredProfile]) -> int:
        added = 0
        for number, name, mood, transcript, path in self._legacy_moods():
            profile_id, mood_id = self._legacy_id(name), self._legacy_id(name, mood)
            profile = profiles.get(profile_id) or next(
                (item for item in profiles.values() if item.name == name),
                StoredProfile(id=profile_id, name=name),
            )
            if any(item.id == mood_id or item.mood == mood for item in profile.moods):
                continue
            try:
                with path.open("rb") as source:
                    audio = VoiceAudioEditor.read_upload(path.name, source)
            except LEGACY_ERRORS as exc:
                logger.warning("Skipping legacy voice on line %d: %s", number, exc)
                continue
            voice_mood = self._mood(
                profile.id, mood_id, mood, transcript, AudioRecipe()
            )
            self._persist_audio(voice_mood, audio.data, audio)
            profile.moods.append(voice_mood)
            profiles[profile.id] = profile
            added += 1
        return added

    def initialize(self) -> None:
        with self._lock:
            if self.index.exists():
                return
            profiles: dict[str, StoredProfile] = {}
            self._merge_legacy(profiles)
            self._write_manifest(profiles)

    def import_legacy(self) -> int:
        """Copy legacy moods missing from the manifest; return how many."""
        with self._lock:
            profiles = self._read_manifest() if self.index.exists() else {}
            added = self._merge_legacy(profiles)
            self._write_manifest(profiles)
            return added

    def _read_manifest(self) -> dict[str, StoredProfile]:
        self.initialize()
        return {
            record["id"]: StoredProfile.model_validate(record)
            for record in json.loads(self.index.read_text(encoding="utf-8"))
        }

    def _write_manifest(self, profiles: dict[str, StoredProfile]) -> None:
        records = [profile.model_dump() for profile in profiles.values()]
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

    @staticmethod
    def _find_mood(profile: StoredProfile, mood_id: str) -> StoredMood:
        for voice_mood in profile.moods:
            if voice_mood.id == mood_id:
                return voice_mood
        raise ProfileNotFound("Voice mood not found.")

    def get_mood(self, profile_id: str, mood_id: str) -> StoredMood:
        return self._find_mood(self.get(profile_id), mood_id)

    def audio_path(self, voice_mood: StoredMood, original: bool = False) -> Path:
        try:
            path = self._resolve_path(
                self.root, voice_mood.original if original else voice_mood.reference
            )
        except ValueError as exc:
            raise ProfileNotFound("Reference WAV not found.") from exc
        if not path.is_file():
            raise ProfileNotFound("Reference WAV not found.")
        return path

    def prepare_audio(
        self, current: StoredMood | None, recipe: AudioRecipe, upload: WavUpload | None
    ) -> bytes | Path:
        if upload is not None:
            edited = VoiceAudioEditor.render(upload.decoded, recipe)
            return upload.data if edited is None else edited
        if current is None:
            raise ValueError("A reference WAV is required.")
        source = self.audio_path(current, original=True)
        edited = VoiceAudioEditor.render(source, recipe)
        return source if edited is None else edited

    def reference(self, name: str, mood: str) -> tuple[Path, str]:
        for profile in self.list():
            if profile.name == name:
                for voice_mood in profile.moods:
                    if voice_mood.mood == mood:
                        return self.audio_path(voice_mood), voice_mood.transcript
        raise ProfileNotFound("Voice profile or mood not found.")

    @staticmethod
    def _required(value: str, field: str, limit: int) -> str:
        value = value.strip()
        if not value or len(value) > limit:
            raise ValueError(f"{field} must have between 1 and {limit} characters.")
        return value

    def _unique_name(
        self, name: str, profile_id: str, profiles: dict[str, StoredProfile]
    ) -> str:
        name = self._required(name, "Profile name", 100)
        if any(p.id != profile_id and p.name == name for p in profiles.values()):
            raise ValueError("That profile name is already in use.")
        return name

    def rename(self, profile_id: str, name: str) -> VoiceProfile:
        with self._lock:
            profiles = self._read_manifest()
            profile = self._profile(profiles, profile_id)
            profile.name = self._unique_name(name, profile.id, profiles)
            self._write_manifest(profiles)
            return profile

    def save_mood(
        self,
        profile_id: str | None,
        mood_id: str | None,
        *,
        name: str | None = None,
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
                    name=self._unique_name(name or "", identifier, profiles),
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
