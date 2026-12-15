from unittest.mock import patch

import pytest

from app.service.speech.voice_profile_repository import VoiceProfile, VoiceSample


@pytest.mark.usefixtures("client")
@patch("app.controller.speech_controller.tts_service.generate_speech")
def test_generate_speech_success(mock_generate, client):
    mock_generate.return_value = {
        "filepath": "/api/speech/output/Fiora_hello_01.mp3",
        "filename": "Fiora_hello_01.mp3",
        "mode": "clone",
    }

    payload = {
        "mode": "clone",
        "text": "Hello world",
        "lang": "English",
        "name": "Fiora",
        "ref": "normal",
        "filename": "hello",
    }

    response = client.post("/api/speech/generate", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "Fiora_hello_01.mp3"
    assert data["mode"] == "clone"


@pytest.mark.usefixtures("client")
def test_generate_speech_validation_error(client):
    response = client.post("/api/speech/generate", json={})

    assert response.status_code == 400
    assert "error" in response.json()


@pytest.mark.usefixtures("client")
def test_generate_speech_clone_requires_name_and_ref(client):
    payload = {"mode": "clone", "text": "Hello", "lang": "English"}

    response = client.post("/api/speech/generate", json=payload)

    assert response.status_code == 400
    assert "error" in response.json()


@pytest.mark.usefixtures("client")
def test_generate_speech_generate_requires_instruct(client):
    payload = {"mode": "generate", "text": "Hello", "lang": "English"}

    response = client.post("/api/speech/generate", json=payload)

    assert response.status_code == 400
    assert "error" in response.json()


@pytest.mark.usefixtures("client")
@patch("app.controller.speech_controller.tts_service.generate_speech")
def test_generate_speech_bad_reference(mock_generate, client):
    # Unknown dataset reference surfaces as a 400
    mock_generate.side_effect = ValueError("No reference found for name 'X'")

    payload = {
        "mode": "clone",
        "text": "Hello",
        "lang": "English",
        "name": "X",
        "ref": "normal",
    }

    response = client.post("/api/speech/generate", json=payload)

    assert response.status_code == 400
    assert "error" in response.json()


@pytest.mark.usefixtures("client")
@patch("app.controller.speech_controller.tts_service.generate_speech")
def test_generate_speech_service_failure(mock_generate, client):
    # An unexpected crash (e.g. sidecar unreachable) surfaces as a 500
    mock_generate.side_effect = Exception("Sidecar unreachable")

    payload = {
        "mode": "generate",
        "text": "Hello",
        "lang": "English",
        "instruct": "A calm voice",
    }

    response = client.post("/api/speech/generate", json=payload)

    assert response.status_code == 500
    assert response.json()["error"] == "Internal model error"


@pytest.mark.usefixtures("client")
@patch("app.controller.speech_controller.tts_service.get_tts_status")
def test_get_status_route(mock_status, client):
    mock_status.return_value = {"provider": "mlx-audio", "available": True}

    response = client.get("/api/speech/status")

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "mlx-audio"
    assert data["available"] is True


@pytest.mark.usefixtures("client")
@patch("app.controller.speech_controller.VoiceProfileRepository.list")
def test_get_characters_route(mock_profiles, client):
    mock_profiles.return_value = [
        VoiceProfile(
            id="one",
            name="Fiora",
            samples=[
                VoiceSample(id="a", mood="normal", transcript="A"),
                VoiceSample(id="b", mood="happy", transcript="B"),
            ],
        )
    ]

    response = client.get("/api/speech/characters")

    assert response.status_code == 200
    assert response.json() == {
        "characters": [{"name": "Fiora", "refs": ["happy", "normal"]}]
    }


@pytest.mark.usefixtures("client")
@patch("app.controller.speech_controller.LanguageService.get_supported_languages")
def test_get_languages_route(mock_languages, client):
    mock_languages.return_value = ["Japanese", "English"]

    response = client.get("/api/speech/languages")

    assert response.status_code == 200
    assert response.json() == {"languages": ["Japanese", "English"]}
