from unittest.mock import patch

import pytest

from app.model.speech.transcription import (
    Transcription,
    TranscriptionError,
    TranscriptionErrorCode,
)
from app.service.speech import stt_service
from tests.fakes.fake_stt_gateway import FakeSTTGateway


def run(text):
    result = Transcription(text=text, duration=2.0)
    with (
        patch.object(stt_service.stt_gateway, "transcribe", return_value=result),
        patch.object(stt_service.stt_gateway, "get_provider_name", return_value="fake"),
    ):
        return stt_service.transcribe(b"audio", "audio/webm")


def test_injected_gateway_success_and_provider_error():
    gateway = FakeSTTGateway(Transcription("猫", 2.0))
    service = stt_service.STTService(gateway)
    assert service.transcribe(b"audio", "audio/webm")["text"] == "猫"
    assert gateway.calls == [(b"audio", "audio/webm")]

    gateway.outcome = TranscriptionError(
        TranscriptionErrorCode.INVALID_AUDIO, "Unusable recording"
    )
    with pytest.raises(TranscriptionError) as error:
        service.transcribe(b"audio", "audio/webm")
    assert error.value is gateway.outcome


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
