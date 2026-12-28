from io import BytesIO

import pytest

from app.service.speech.voice_audio_editor import AudioRecipe, VoiceAudioEditor
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    VoiceProfileRepository,
)
from tests.fakes.fake_s3_gateway import FakeS3Gateway
from tests.fakes.fake_voice_profile_gateway import FakeVoiceProfileGateway


def test_avatars_use_injected_media_storage(tmp_path, wav, png):
    gateway = FakeS3Gateway()
    repo = VoiceProfileRepository(tmp_path, gateway, FakeVoiceProfileGateway())
    profile = repo.save_mood(
        None,
        None,
        name="Yui",
        japanese_name="ゆい",
        mood="Calm",
        transcript="Hello",
        upload=VoiceAudioEditor.read_upload("clip.wav", BytesIO(wav())),
    )
    assert not repo.learner_has_avatar()
    with pytest.raises(ProfileNotFound, match="Profile picture not found"):
        repo.read_avatar(profile.id)
    source = png()
    repo.save_profile_avatar(profile.id, BytesIO(source))
    repo.save_learner_avatar(BytesIO(source))
    assert repo.learner_has_avatar()
    assert repo.read_avatar(profile.id) == gateway.get_object(
        f"{profile.id}/avatar.png"
    )
    assert repo.read_avatar() == gateway.get_object("_learner/avatar.png")
    repo.delete_avatar(profile.id)
    repo.delete_avatar()
    repo.delete_avatar()
    assert not gateway.object_exists(f"{profile.id}/avatar.png")
    assert not repo.get(profile.id).has_avatar
    assert not repo.learner_has_avatar()
    with pytest.raises(ProfileNotFound, match="Profile picture not found"):
        repo.read_avatar()
    assert not list(tmp_path.iterdir())


def test_original_and_reference_wavs_use_injected_media_storage(tmp_path, wav):
    gateway = FakeS3Gateway()
    repo = VoiceProfileRepository(tmp_path, gateway, FakeVoiceProfileGateway())
    source = wav()
    profile = repo.save_mood(
        None,
        None,
        name="Yui",
        japanese_name="ゆい",
        mood="Calm",
        transcript="Hello",
        upload=VoiceAudioEditor.read_upload("clip.wav", BytesIO(source)),
    )
    mood = repo.get_mood(profile.id, profile.moods[0].id)
    assert repo.read_audio(mood, original=True) == source
    assert repo.read_audio(mood) == source
    with pytest.raises(TypeError, match="requires locally stored reference audio"):
        repo.audio_path(mood)
    repo.save_mood(
        profile.id,
        mood.id,
        mood=mood.mood,
        transcript=mood.transcript,
        recipe=AudioRecipe(start=0.1),
    )
    assert repo.read_audio(mood, original=True) == source
    assert repo.read_audio(mood) != source
    gateway.delete_object(mood.reference)
    with pytest.raises(ProfileNotFound, match="Reference WAV not found"):
        repo.read_audio(mood)
    assert not list(tmp_path.iterdir())
