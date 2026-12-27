from unittest.mock import MagicMock

import pytest

from app.gateway.speech import stt_gateway
from app.model.speech.transcription import TranscriptionError, TranscriptionErrorCode


def test_delegates_to_the_configured_provider(monkeypatch):
    provider = MagicMock()
    monkeypatch.setattr(stt_gateway, "stt_provider", provider)

    result = stt_gateway.transcribe(b"audio", "audio/webm")

    assert result is provider.transcribe.return_value
    provider.transcribe.assert_called_once_with(b"audio", "audio/webm")


def test_without_a_provider_is_unavailable(monkeypatch):
    monkeypatch.setattr(stt_gateway, "stt_provider", None)

    with pytest.raises(TranscriptionError) as error:
        stt_gateway.transcribe(b"audio", "audio/webm")

    assert error.value.code is TranscriptionErrorCode.PROVIDER_UNAVAILABLE
