from enum import StrEnum
from typing import override

from app.form.base_form import BaseForm
from app.model.speech.transcription import TranscriptionError, TranscriptionErrorCode

MAX_AUDIO_BYTES = 10 * 1024 * 1024


class AudioMediaType(StrEnum):
    WEBM = "audio/webm"
    OGG = "audio/ogg"
    MP4 = "audio/mp4"
    MPEG = "audio/mpeg"
    WAV = "audio/wav"
    X_WAV = "audio/x-wav"


class TranscribeForm(BaseForm):
    """
    Form to validate a recorded audio upload.
    """

    def __init__(self, audio: bytes, content_type: str | None):
        self.audio = audio
        # Recorders append codec parameters, e.g. "audio/webm;codecs=opus".
        self.media_type = (content_type or "").split(";")[0].strip().lower()
        super().__init__()

    @override
    def _validate(self):
        if self.media_type not in AudioMediaType:
            raise TranscriptionError(
                TranscriptionErrorCode.UNSUPPORTED_MEDIA_TYPE,
                "Unsupported audio type. Use one of: " + ", ".join(AudioMediaType),
            )
        if not self.audio:
            raise TranscriptionError(
                TranscriptionErrorCode.INVALID_AUDIO, "The recording is empty."
            )
        if len(self.audio) > MAX_AUDIO_BYTES:
            raise TranscriptionError(
                TranscriptionErrorCode.AUDIO_TOO_LARGE, "The recording is too large."
            )
