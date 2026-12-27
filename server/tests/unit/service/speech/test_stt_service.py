from unittest.mock import patch

import pytest

from app.model.speech.transcription import (
    Transcription,
    TranscriptionError,
    TranscriptionErrorCode,
)
from app.service.speech import stt_service


def run(text):
    result = Transcription(text=text, duration=2.0)
    with (
        patch.object(stt_service.stt_gateway, "transcribe", return_value=result),
        patch.object(stt_service.stt_gateway, "get_provider_name", return_value="fake"),
    ):
        return stt_service.transcribe(b"audio", "audio/webm")


def test_returns_transcript_with_provider_and_latency():
    response = run("こんにちは")

    assert response["text"] == "こんにちは"
    assert response["language"] == "ja"
    assert response["duration"] == 2.0
    assert response["provider"] == "fake"
    assert response["model"] == stt_service.config.STT_CONFIG.model
    assert response["latency_ms"] >= 0


def test_empty_transcript_is_no_speech():
    with pytest.raises(TranscriptionError) as error:
        run("")

    assert error.value.code is TranscriptionErrorCode.NO_SPEECH
