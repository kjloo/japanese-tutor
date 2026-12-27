from dataclasses import dataclass
from enum import StrEnum

TRANSCRIPTION_LANGUAGE = "ja"


class TranscriptionErrorCode(StrEnum):
    INVALID_AUDIO = "invalid_audio"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    AUDIO_TOO_LARGE = "audio_too_large"
    AUDIO_TOO_LONG = "audio_too_long"
    NO_SPEECH = "no_speech"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    TRANSCRIPTION_FAILED = "transcription_failed"


class TranscriptionError(Exception):
    """A transcription failure with a code the client can act on."""

    def __init__(self, code: TranscriptionErrorCode, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Transcription:
    text: str
    duration: float
