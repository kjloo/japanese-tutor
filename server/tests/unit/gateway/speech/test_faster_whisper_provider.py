import io
from types import SimpleNamespace
from typing import ClassVar

import av
import faster_whisper
import numpy as np
import pytest

from app.gateway.speech import faster_whisper_provider
from app.gateway.speech.faster_whisper_provider import FasterWhisperProvider
from app.model.speech.transcription import TranscriptionError, TranscriptionErrorCode


def webm_opus(seconds=1.0, rate=48000):
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="webm") as container:
        stream = container.add_stream("libopus", rate=rate, layout="mono")
        samples = np.zeros((1, int(seconds * rate)), dtype=np.int16)
        frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
        frame.sample_rate = rate
        for packet in [*stream.encode(frame), *stream.encode(None)]:
            container.mux(packet)
    return buffer.getvalue()


class FakeModel:
    instances: ClassVar[list] = []
    texts: ClassVar[list] = ["こんにちは。", "元気ですか。"]

    def __init__(self, model, device, compute_type):
        self.options = (model, device, compute_type)
        self.calls = []
        FakeModel.instances.append(self)

    def transcribe(self, samples, **kwargs):
        self.calls.append((samples, kwargs))
        return (SimpleNamespace(text=text) for text in self.texts), None


@pytest.fixture
def model(monkeypatch):
    FakeModel.instances = []
    monkeypatch.setattr(faster_whisper, "WhisperModel", FakeModel)
    return FakeModel


def error_code(provider, audio):
    with pytest.raises(TranscriptionError) as error:
        provider.transcribe(audio, "audio/webm")
    return error.value.code


def test_decodes_browser_webm_and_transcribes_japanese(model):
    provider = FasterWhisperProvider("small", "cpu", "int8")

    result = provider.transcribe(webm_opus(), "audio/webm")
    provider.transcribe(webm_opus(), "audio/webm")

    assert result.text == "こんにちは。元気ですか。"
    assert result.duration == pytest.approx(1.0, abs=0.05)
    assert len(model.instances) == 1
    assert model.instances[0].options == ("small", "cpu", "int8")
    samples, kwargs = model.instances[0].calls[0]
    assert samples.dtype == np.float32
    assert len(samples) == pytest.approx(16000, abs=800)
    assert kwargs["language"] == "ja"
    assert kwargs["vad_filter"] is True


def test_model_load_failure_is_provider_unavailable_and_retried(monkeypatch):
    attempts = []

    def fail(*args, **kwargs):
        attempts.append(args)
        raise OSError("model not found")

    monkeypatch.setattr(faster_whisper, "WhisperModel", fail)
    provider = FasterWhisperProvider("missing", "cpu", "int8")

    for _ in range(2):
        code = error_code(provider, webm_opus())
        assert code is TranscriptionErrorCode.PROVIDER_UNAVAILABLE
    assert len(attempts) == 2


def test_missing_package_is_provider_unavailable(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "faster_whisper", None)

    code = error_code(FasterWhisperProvider("small", "cpu", "int8"), b"x")

    assert code is TranscriptionErrorCode.PROVIDER_UNAVAILABLE


def test_undecodable_audio_is_invalid(model):
    provider = FasterWhisperProvider("small", "cpu", "int8")

    assert error_code(provider, b"not audio") is TranscriptionErrorCode.INVALID_AUDIO


def test_rejects_audio_over_the_duration_limit(model, monkeypatch):
    monkeypatch.setattr(faster_whisper_provider, "MAX_AUDIO_SECONDS", 0.5)
    provider = FasterWhisperProvider("small", "cpu", "int8")

    assert error_code(provider, webm_opus()) is TranscriptionErrorCode.AUDIO_TOO_LONG


def test_inference_failure_is_reported(model, monkeypatch):
    def fail(self, samples, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(FakeModel, "transcribe", fail)
    provider = FasterWhisperProvider("small", "cpu", "int8")

    code = error_code(provider, webm_opus())

    assert code is TranscriptionErrorCode.TRANSCRIPTION_FAILED
