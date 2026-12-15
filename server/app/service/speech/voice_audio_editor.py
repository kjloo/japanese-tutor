import io
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy as np
import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field

MAX_WAV_BYTES = 32 * 1024 * 1024
MAX_SECONDS = 180


class TimeRange(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    start: float = Field(ge=0)
    end: float = Field(gt=0)


class AudioRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    start: float = Field(default=0, ge=0)
    end: float | None = Field(default=None, gt=0)
    cuts: list[TimeRange] = Field(default_factory=list, max_length=100)
    gain_db: float = Field(default=0, ge=-60, le=24)


@dataclass(frozen=True)
class DecodedWav:
    samples: np.ndarray
    rate: int


@dataclass(frozen=True)
class WavUpload:
    data: bytes
    decoded: DecodedWav


class VoiceAudioEditor:
    @staticmethod
    def read_upload(filename: str, source: BinaryIO) -> WavUpload:
        data = source.read(MAX_WAV_BYTES + 1)
        if Path(filename).suffix.lower() != ".wav" or len(data) > MAX_WAV_BYTES:
            raise ValueError("Upload a WAV file no larger than 32 MiB.")
        return WavUpload(data, VoiceAudioEditor._decode(io.BytesIO(data)))

    @staticmethod
    def _decode(source: Path | io.BytesIO) -> DecodedWav:
        try:
            with sf.SoundFile(source) as wav:
                if (
                    wav.format not in ("WAV", "WAVEX")
                    or not wav.subtype.startswith(("PCM_", "FLOAT", "DOUBLE"))
                    or not 1 <= wav.channels <= 2
                    or not 1 <= wav.samplerate <= 192000
                    or not 0 < wav.frames <= wav.samplerate * MAX_SECONDS
                ):
                    raise ValueError(
                        "Use an uncompressed mono or stereo WAV up to 3 minutes."
                    )
                rate = wav.samplerate
                audio = wav.read(dtype="float64", always_2d=True)
        except (sf.LibsndfileError, OSError) as exc:
            raise ValueError("Could not read the reference WAV.") from exc
        if not len(audio) or not np.isfinite(audio).all():
            raise ValueError("The WAV has no usable audio.")
        return DecodedWav(audio, rate)

    @staticmethod
    def render(
        source: Path | io.BytesIO | DecodedWav, recipe: AudioRecipe
    ) -> bytes | None:
        decoded = (
            source
            if isinstance(source, DecodedWav)
            else VoiceAudioEditor._decode(source)
        )
        audio, rate = decoded.samples, decoded.rate
        if recipe == AudioRecipe():
            return None
        start = round(recipe.start * rate)
        end = len(audio) if recipe.end is None else round(recipe.end * rate)
        if not start < end <= len(audio):
            raise ValueError("Trim boundaries must leave audio within the WAV.")
        spans = []
        cursor = start
        previous_end = 0
        for cut in sorted(recipe.cuts, key=lambda c: c.start):
            left = round(cut.start * rate)
            right = round(cut.end * rate)
            if not previous_end <= left < right <= len(audio):
                raise ValueError(
                    "Cuts must not overlap or extend outside the source audio."
                )
            previous_end = right
            left, right = max(left, start), min(right, end)
            if left >= right:
                continue
            spans.append(audio[cursor:left])
            cursor = right
        spans.append(audio[cursor:end])
        edited = np.concatenate(spans)
        if not len(edited):
            raise ValueError("Leave some audio after trimming and cutting.")
        edited *= 10 ** (recipe.gain_db / 20)
        if np.abs(edited).max() > 1:
            raise ValueError("This gain would clip the audio. Lower the gain.")
        output = io.BytesIO()
        sf.write(output, edited, rate, format="WAV", subtype="FLOAT")
        return output.getvalue()
