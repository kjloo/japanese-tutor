import pytest

from app.gateway.speech import stt_gateway
from app.model.speech.transcription import (
    Transcription,
    TranscriptionError,
    TranscriptionErrorCode,
)


class FakeProvider:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def transcribe(self, audio, media_type):
        self.calls.append((audio, media_type))
        if isinstance(self.outcome, TranscriptionError):
            raise self.outcome
        return self.outcome

    def get_provider_name(self):
        return "fake"


def post(client, monkeypatch, outcome, content_type="audio/webm;codecs=opus"):
    provider = FakeProvider(outcome)
    monkeypatch.setattr(stt_gateway, "stt_provider", provider)
    response = client.post(
        "/api/speech/transcribe",
        files={"audio": ("recording.webm", b"audio", content_type)},
    )
    return response, provider


def test_transcribes_an_uploaded_recording(client, monkeypatch):
    response, provider = post(client, monkeypatch, Transcription("日本語", 1.5))

    assert response.status_code == 200
    assert response.json()["text"] == "日本語"
    assert provider.calls == [(b"audio", "audio/webm")]


def test_silence_is_an_explicit_error(client, monkeypatch):
    response, _ = post(client, monkeypatch, Transcription("", 1.5))

    assert response.status_code == 422
    assert response.json()["code"] == "no_speech"
    assert "No speech" in response.json()["error"]


@pytest.mark.parametrize(
    ("code", "status"),
    [
        (TranscriptionErrorCode.PROVIDER_UNAVAILABLE, 503),
        (TranscriptionErrorCode.INVALID_AUDIO, 400),
        (TranscriptionErrorCode.AUDIO_TOO_LONG, 413),
        (TranscriptionErrorCode.TRANSCRIPTION_FAILED, 500),
    ],
)
def test_provider_errors_keep_their_code(client, monkeypatch, code, status):
    response, _ = post(client, monkeypatch, TranscriptionError(code, "nope"))

    assert response.status_code == status
    assert response.json() == {"error": "nope", "code": code}


def test_unsupported_upload_never_reaches_the_provider(client, monkeypatch):
    response, provider = post(
        client, monkeypatch, Transcription("x", 1), content_type="text/plain"
    )

    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_media_type"
    assert provider.calls == []


def test_missing_audio_field(client):
    assert client.post("/api/speech/transcribe").status_code == 422
