import os
from pathlib import Path
from unittest.mock import patch

import pytest

from app.module import gateway_module
from app.service.speech import tts_service
from tests.fakes.fake_tts_gateway import FakeTTSGateway


def test_synthesis_uses_injected_gateway(monkeypatch, tmp_path):
    monkeypatch.setattr(tts_service, "OUTPUT_DIR", tmp_path)
    gateway = FakeTTSGateway(b"audio")
    service = tts_service.TTSService(gateway)
    result = service.generate_speech(
        {
            "text": "猫",
            "lang": "Japanese",
            "instruct": "Quiet",
            "top_k": "12",
        }
    )
    [request] = gateway.calls
    assert (
        request.mode,
        request.text,
        request.language,
        request.instruct,
        request.top_k,
    ) == (
        "generate",
        "猫",
        "Japanese",
        "Quiet",
        12,
    )
    assert (tmp_path / result["filename"]).read_bytes() == b"audio"
    assert service.get_tts_status() == {"provider": "fake", "available": True}


def test_injected_gateway_reports_missing_session_audio():
    service = tts_service.TTSService(FakeTTSGateway())
    with pytest.raises(tts_service.ServiceError, match="no session voice audio"):
        service.create_session_voice("Quiet")


@patch("app.module.gateway_module.tts_gateway")
def test_generate_speech_clone_calls_gateway(mock_gateway, tmp_path):
    out_path = tmp_path / "Fiora_hello_01.mp3"
    mock_gateway.synthesize.return_value = b"fake-mp3-bytes"

    with (
        patch.object(
            tts_service.VoiceProfileRepository,
            "reference",
            return_value=(tmp_path / "ref.wav", "ref transcript"),
        ),
        patch.object(tts_service.tts_config, "reference_root", None),
        patch.object(tts_service, "get_unique_path", return_value=out_path),
    ):
        result = tts_service.generate_speech(
            {
                "mode": "clone",
                "text": "Hello world",
                "lang": "English",
                "name": "Fiora",
                "ref": "normal",
                "filename": "hello",
            }
        )

    assert result == {
        "filepath": "/api/speech/output/Fiora_hello_01.mp3",
        "filename": "Fiora_hello_01.mp3",
        "mode": "clone",
    }
    assert out_path.read_bytes() == b"fake-mp3-bytes"

    request = mock_gateway.synthesize.call_args[0][0]
    assert request.mode == "clone"
    assert request.text == "Hello world"
    assert request.language == "English"
    assert request.reference_text == "ref transcript"
    assert request.reference_audio.endswith("ref.wav")


@patch("app.module.gateway_module.tts_gateway")
def test_generate_speech_clone_uses_sidecar_voice_path(
    mock_gateway, monkeypatch, tmp_path
):
    voices = tmp_path / "data" / "voices"
    monkeypatch.setattr(tts_service.tts_config, "voices_dir", voices)
    monkeypatch.setattr(
        tts_service.VoiceProfileRepository,
        "reference",
        lambda self, name, mood: (
            voices / "profile" / "mood" / "reference.wav",
            "reference",
        ),
    )
    host_voices = tmp_path / "host checkout" / "data" / "voices"
    monkeypatch.setattr(tts_service.tts_config, "reference_root", str(host_voices))
    monkeypatch.setattr(
        tts_service, "get_unique_path", lambda *args, **kwargs: tmp_path / "clone.mp3"
    )
    mock_gateway.synthesize.return_value = b"fake-mp3"

    tts_service.generate_speech(
        {
            "mode": "clone",
            "text": "Hello",
            "lang": "English",
            "name": "Fiora",
            "ref": "normal",
        }
    )

    request = mock_gateway.synthesize.call_args[0][0]
    assert (
        Path(request.reference_audio)
        == host_voices / "profile" / "mood" / "reference.wav"
    )


@patch("app.module.gateway_module.tts_gateway")
def test_generate_speech_generate_uses_instruct_and_sampling(mock_gateway, tmp_path):
    out_path = tmp_path / "Design_hello_01.mp3"
    mock_gateway.synthesize.return_value = b"fake-mp3-bytes"

    with patch.object(tts_service, "get_unique_path", return_value=out_path):
        result = tts_service.generate_speech(
            {
                "mode": "generate",
                "text": "Hello world",
                "lang": "English",
                "filename": "hello",
                "instruct": "A calm voice",
                "temperature": 0.8,
                "top_k": "40",
                "top_p": 0.95,
                "repetition_penalty": 1.1,
                "max_tokens": "1024",
            }
        )

    assert result["mode"] == "generate"
    assert result["filename"] == "Design_hello_01.mp3"

    request = mock_gateway.synthesize.call_args[0][0]
    assert request.mode == "generate"
    assert request.instruct == "A calm voice"
    # Sampling values are coerced to numbers
    assert request.temperature == 0.8
    assert request.top_k == 40
    assert request.top_p == 0.95
    assert request.repetition_penalty == 1.1
    assert request.max_tokens == 1024
    assert request.reference_audio is None


@patch("app.module.gateway_module.tts_gateway")
def test_generate_speech_raises_on_gateway_failure(mock_gateway):
    mock_gateway.synthesize.return_value = None

    with pytest.raises(Exception, match="TTS provider returned no audio"):
        tts_service.generate_speech(
            {
                "mode": "generate",
                "text": "Hello",
                "lang": "English",
                "instruct": "A calm voice",
            }
        )


def test_generate_speech_invalid_mode():
    with pytest.raises(ValueError, match="Invalid mode"):
        tts_service.generate_speech({"mode": "bogus", "text": "Hi", "lang": "English"})


def test_expired_session_reference_is_not_recreated(monkeypatch, voice_store, wav):
    with patch.object(
        gateway_module.tts_gateway, "synthesize", return_value=wav()
    ) as gateway:
        voice = tts_service.create_session_voice("A calm voice")
        reference = next(voice_store.rglob("reference.wav"))
        os.utime(reference, (0, 0))
        with pytest.raises(tts_service.ProfileNotFound, match="expired"):
            tts_service.generate_speech(
                {
                    "mode": "clone",
                    "text": "こんにちは",
                    "lang": "Japanese",
                    "session_voice_id": voice["session_voice_id"],
                }
            )
        gateway.assert_called_once()
        tts_service.create_session_voice("Another voice")
        assert not reference.exists()


@pytest.mark.parametrize("audio", [None, b"not an audio file"])
def test_failed_voice_design_does_not_publish_a_session_voice(
    monkeypatch, voice_store, audio
):
    monkeypatch.setattr(gateway_module.tts_gateway, "synthesize", lambda _: audio)
    with pytest.raises(tts_service.ServiceError):
        tts_service.create_session_voice("A calm voice")
    assert not list(voice_store.rglob("reference.wav"))
