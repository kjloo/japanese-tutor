from types import SimpleNamespace
from unittest.mock import Mock

from app.gateway.speech.configured_tts_gateway import ConfiguredTTSGateway
from app.gateway.speech.tts_synthesis_request import TTSSynthesisRequest


def test_synthesis_translates_domain_options_to_sidecar_fields():
    provider = Mock()
    provider.generate_speech.return_value = b"wav"
    gateway = ConfiguredTTSGateway(
        provider, SimpleNamespace(clone_model="clone-v1", design_model="design-v1")
    )
    result = gateway.synthesize(
        TTSSynthesisRequest(
            mode="clone",
            text="猫",
            language="Japanese",
            response_format="wav",
            reference_audio="/voices/clip.wav",
            reference_text="猫",
            temperature=0.0,
            top_k=1,
        )
    )
    assert result == b"wav"
    provider.generate_speech.assert_called_once_with(
        {
            "model": "clone-v1",
            "input": "猫",
            "lang_code": "Japanese",
            "response_format": "wav",
            "ref_audio": "/voices/clip.wav",
            "ref_text": "猫",
            "temperature": 0.0,
            "top_k": 1,
        }
    )
