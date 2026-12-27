import io
from unittest.mock import create_autospec, patch

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.controller import voice_profile_controller as controller
from app.service.speech.voice_audio_editor import AudioRecipe, WavUpload
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    VoiceProfileRepository,
)


@pytest.fixture
def repo():
    instance = create_autospec(VoiceProfileRepository, instance=True)
    with patch.object(VoiceProfileRepository, "configured", return_value=instance):
        yield instance


def test_create_profile_validates_upload_and_passes_it_to_repository(repo):
    upload = UploadFile(io.BytesIO(b"upload"), filename="ref.wav")
    validated = create_autospec(WavUpload, instance=True)
    with patch.object(
        controller.VoiceAudioEditor, "read_upload", return_value=validated
    ) as read:
        result = controller.create_profile(
            "Calm", "Hello", upload, name="Yui", japanese_name="ゆい"
        )

    read.assert_called_once_with("ref.wav", upload.file)
    repo.save_mood.assert_called_once_with(
        None,
        None,
        name="Yui",
        japanese_name="ゆい",
        mood="Calm",
        transcript="Hello",
        upload=validated,
        recipe=None,
    )
    assert result is repo.save_mood.return_value


def test_update_rejects_malformed_recipe_without_saving(repo):
    with pytest.raises(HTTPException) as error:
        controller.update_mood(
            "profile", "voice_mood", "Calm", "Hello", recipe='{"gain_db": 60}'
        )

    assert error.value.status_code == 400
    assert "gain_db" in error.value.detail
    repo.save_mood.assert_not_called()


def test_missing_mood_audio_becomes_not_found(repo):
    repo.get_mood.side_effect = ProfileNotFound("Voice mood not found.")
    with pytest.raises(HTTPException) as error:
        controller.mood_audio("profile", "voice_mood")

    assert (error.value.status_code, error.value.detail) == (
        404,
        "Voice mood not found.",
    )
    repo.audio_path.assert_not_called()


def test_preview_prepares_reference_without_saving(repo):
    repo.prepare_audio.return_value = b"rendered"
    response = controller.preview_mood("profile", "voice_mood", '{"gain_db": -6}')

    repo.get_mood.assert_called_once_with("profile", "voice_mood")
    repo.prepare_audio.assert_called_once_with(
        repo.get_mood.return_value, AudioRecipe(gain_db=-6), None
    )
    assert (response.media_type, response.body) == ("audio/wav", b"rendered")
    repo.save_mood.assert_not_called()


def test_preview_streams_unchanged_original(repo, tmp_path):
    source = tmp_path / "original.wav"
    repo.prepare_audio.return_value = source

    response = controller.preview_mood("profile", "voice_mood", "{}")

    assert isinstance(response, FileResponse)
    assert response.path == source
    assert response.media_type == "audio/wav"
