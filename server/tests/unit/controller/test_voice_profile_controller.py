import io
from unittest.mock import create_autospec, patch

import pytest
from fastapi import HTTPException, UploadFile

from app.controller import voice_profile_controller as controller
from app.service.speech.voice_audio_editor import AudioRecipe
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    VoiceProfileRepository,
)


@pytest.fixture
def repo():
    instance = create_autospec(VoiceProfileRepository, instance=True)
    with patch.object(VoiceProfileRepository, "configured", return_value=instance):
        yield instance


def test_create_profile_validates_upload_and_passes_bytes_to_repository(repo):
    upload = UploadFile(io.BytesIO(b"upload"), filename="ref.wav")
    with patch.object(
        controller.VoiceAudioEditor, "read_upload", return_value=b"validated"
    ) as read:
        result = controller.create_profile("Yui", "Calm", "Hello", upload)

    read.assert_called_once_with("ref.wav", upload.file)
    repo.save_sample.assert_called_once_with(
        None, None, name="Yui", mood="Calm", transcript="Hello", upload=b"validated"
    )
    assert result is repo.save_sample.return_value


def test_update_rejects_malformed_recipe_without_saving(repo):
    with pytest.raises(HTTPException) as error:
        controller.update_sample(
            "profile", "sample", "Calm", "Hello", recipe='{"gain_db": 60}'
        )

    assert error.value.status_code == 400
    assert "gain_db" in error.value.detail
    repo.save_sample.assert_not_called()


def test_missing_sample_audio_becomes_not_found(repo):
    repo.get_sample.side_effect = ProfileNotFound("Voice sample not found.")
    with pytest.raises(HTTPException) as error:
        controller.sample_audio("profile", "sample")

    assert (error.value.status_code, error.value.detail) == (
        404,
        "Voice sample not found.",
    )
    repo.audio_path.assert_not_called()


def test_preview_renders_from_original_without_saving(repo, tmp_path):
    source = tmp_path / "original.wav"
    repo.audio_path.return_value = source
    with patch.object(
        controller.VoiceAudioEditor, "render", return_value=b"rendered"
    ) as render:
        response = controller.preview_sample("profile", "sample", '{"gain_db": -6}')

    repo.get_sample.assert_called_once_with("profile", "sample")
    repo.audio_path.assert_called_once_with(repo.get_sample.return_value, original=True)
    render.assert_called_once_with(source, AudioRecipe(gain_db=-6))
    assert (response.media_type, response.body) == ("audio/wav", b"rendered")
    repo.save_sample.assert_not_called()
