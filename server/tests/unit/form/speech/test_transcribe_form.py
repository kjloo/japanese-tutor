import pytest

from app.form.speech import transcribe_form
from app.form.speech.transcribe_form import TranscribeForm
from app.model.speech.transcription import TranscriptionError, TranscriptionErrorCode


@pytest.mark.parametrize(
    ("content_type", "media_type"),
    [
        ("audio/webm;codecs=opus", "audio/webm"),
        ("audio/ogg; codecs=opus", "audio/ogg"),
        ("audio/mp4", "audio/mp4"),
        ("AUDIO/WAV", "audio/wav"),
        ("audio/x-wav", "audio/x-wav"),
        ("audio/mpeg", "audio/mpeg"),
    ],
)
def test_accepts_recorder_formats(content_type, media_type):
    form = TranscribeForm(b"data", content_type)

    assert form.media_type == media_type
    assert form.audio == b"data"


@pytest.mark.parametrize(
    ("audio", "content_type", "code"),
    [
        (b"data", "text/plain", TranscriptionErrorCode.UNSUPPORTED_MEDIA_TYPE),
        (b"data", None, TranscriptionErrorCode.UNSUPPORTED_MEDIA_TYPE),
        (b"", "audio/webm", TranscriptionErrorCode.INVALID_AUDIO),
    ],
)
def test_rejects_invalid_upload(audio, content_type, code):
    with pytest.raises(TranscriptionError) as error:
        TranscribeForm(audio, content_type)

    assert error.value.code is code


def test_rejects_oversized_upload(monkeypatch):
    monkeypatch.setattr(transcribe_form, "MAX_AUDIO_BYTES", 3)

    with pytest.raises(TranscriptionError) as error:
        TranscribeForm(b"data", "audio/webm")

    assert error.value.code is TranscriptionErrorCode.AUDIO_TOO_LARGE
