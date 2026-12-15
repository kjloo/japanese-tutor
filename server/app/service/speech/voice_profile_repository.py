import io
import json
import os
from pathlib import Path
from threading import RLock
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import BaseModel, Field

from app.module.logging_module import logger
from app.module.tts_module import tts_config
from app.service.speech.voice_audio_editor import AudioRecipe, VoiceAudioEditor


class VoiceSample(BaseModel):
    id: str
    mood: str
    transcript: str
    recipe: AudioRecipe = Field(default_factory=AudioRecipe)


class VoiceProfile(BaseModel):
    id: str
    name: str
    samples: list[VoiceSample] = Field(default_factory=list)


class StoredSample(VoiceSample):
    original: str
    reference: str


class StoredProfile(VoiceProfile):
    samples: list[StoredSample] = Field(default_factory=list)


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
    def _sample(
        profile_id: str, sample_id: str, mood: str, transcript: str, recipe: AudioRecipe
    ) -> StoredSample:
        prefix = f"{profile_id}/{sample_id}"
        return StoredSample(
            id=sample_id,
            mood=mood,
            transcript=transcript,
            recipe=recipe,
            original=f"{prefix}/original.wav",
            reference=f"{prefix}/reference.wav",
        )

    def initialize(self) -> None:
        with self._lock:
            if self.index.exists():
                return
            profiles: dict[str, StoredProfile] = {}
            if self.legacy_dataset.is_file():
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
                                    isinstance(value, str)
                                    for value in (name, mood, transcript)
                                )
                                or not name
                                or not mood
                            ):
                                raise ValueError("Invalid voice metadata.")
                            path = (legacy_root / row["audio"]).resolve()
                            if not path.is_relative_to(legacy_root):
                                raise ValueError(
                                    "Reference is outside the legacy dataset."
                                )
                            with path.open("rb") as source:
                                audio = VoiceAudioEditor.read_upload(path.name, source)
                        except (
                            KeyError,
                            AttributeError,
                            TypeError,
                            ValueError,
                            OSError,
                        ) as exc:
                            logger.warning(
                                "Skipping legacy voice on line %d: %s", number, exc
                            )
                            continue
                        profile_id, sample_id = self._legacy_id(name), self._legacy_id(
                            name, mood
                        )
                        profile = profiles.setdefault(
                            profile_id, StoredProfile(id=profile_id, name=name)
                        )
                        if any(item.id == sample_id for item in profile.samples):
                            continue
                        sample = self._sample(
                            profile_id, sample_id, mood, transcript, AudioRecipe()
                        )
                        self._atomic_write(self.root / sample.original, audio)
                        self._atomic_write(self.root / sample.reference, audio)
                        profile.samples.append(sample)
            self._write_manifest(profiles)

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

    def get(self, profile_id: str) -> StoredProfile:
        profile = self._read_manifest().get(profile_id)
        if profile is None:
            raise ProfileNotFound("Voice profile not found.")
        return profile

    def get_sample(self, profile_id: str, sample_id: str) -> StoredSample:
        for sample in self.get(profile_id).samples:
            if sample.id == sample_id:
                return sample
        raise ProfileNotFound("Voice sample not found.")

    def audio_path(self, sample: StoredSample, original: bool = False) -> Path:
        path = (
            self.root / (sample.original if original else sample.reference)
        ).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ProfileNotFound("Reference WAV not found.")
        return path

    def reference(self, name: str, mood: str) -> tuple[Path, str]:
        for profile in self.list():
            if profile.name == name:
                for sample in profile.samples:
                    if sample.mood == mood:
                        return self.audio_path(sample), sample.transcript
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
            profile = profiles.get(profile_id)
            if profile is None:
                raise ProfileNotFound("Voice profile not found.")
            profile.name = self._unique_name(name, profile.id, profiles)
            self._write_manifest(profiles)
            return profile

    def save_sample(
        self,
        profile_id: str | None,
        sample_id: str | None,
        *,
        name: str | None = None,
        mood: str,
        transcript: str,
        upload: bytes | None = None,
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
                profile = profiles.get(profile_id)
                if profile is None:
                    raise ProfileNotFound("Voice profile not found.")
            current = next(
                (sample for sample in profile.samples if sample.id == sample_id), None
            )
            if sample_id is not None and current is None:
                raise ProfileNotFound("Voice sample not found.")
            mood = self._required(mood, "Mood", 100)
            transcript = self._required(transcript, "Reference transcript", 10000)
            if any(
                sample.id != sample_id and sample.mood == mood
                for sample in profile.samples
            ):
                raise ValueError("That mood is already in use.")
            if upload is None and current is None:
                raise ValueError("A reference WAV is required.")
            if recipe is None:
                recipe = current.recipe if current and upload is None else AudioRecipe()
            sample = self._sample(
                profile.id, sample_id or uuid4().hex, mood, transcript, recipe
            )
            if upload is not None or recipe != current.recipe:
                source = (
                    io.BytesIO(upload)
                    if upload is not None
                    else self.audio_path(current, original=True)
                )
                rendered = VoiceAudioEditor.render(source, recipe)
                if rendered is None:
                    rendered = upload if upload is not None else source.read_bytes()
                if upload is not None:
                    self._atomic_write(self.root / sample.original, upload)
                self._atomic_write(self.root / sample.reference, rendered)
            if current is None:
                profile.samples.append(sample)
            else:
                profile.samples[profile.samples.index(current)] = sample
            profiles[profile.id] = profile
            self._write_manifest(profiles)
            return profile
