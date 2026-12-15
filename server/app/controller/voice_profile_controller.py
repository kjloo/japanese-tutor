import io
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.service.speech.voice_audio_editor import AudioRecipe, VoiceAudioEditor
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    VoiceProfile,
    VoiceProfileRepository,
)

profile_routes = APIRouter(prefix="/profiles")
WavUpload = Annotated[UploadFile, File()]
FormText = Annotated[str, Form()]


class ProfileName(BaseModel):
    name: str


@contextmanager
def profile_repository():
    try:
        yield VoiceProfileRepository.configured()
    except ProfileNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@profile_routes.get("", response_model=list[VoiceProfile])
def list_profiles():
    with profile_repository() as repo:
        return repo.list()


@profile_routes.post("", status_code=201, response_model=VoiceProfile)
def create_profile(
    name: FormText, mood: FormText, transcript: FormText, wav: WavUpload
):
    with profile_repository() as repo:
        return repo.save_mood(
            None,
            None,
            name=name,
            mood=mood,
            transcript=transcript,
            upload=VoiceAudioEditor.read_upload(wav.filename or "", wav.file),
        )


@profile_routes.get("/{profile_id}", response_model=VoiceProfile)
def get_profile(profile_id: str):
    with profile_repository() as repo:
        return repo.get(profile_id)


@profile_routes.put("/{profile_id}", response_model=VoiceProfile)
def rename_profile(profile_id: str, payload: ProfileName):
    with profile_repository() as repo:
        return repo.rename(profile_id, payload.name)


@profile_routes.post(
    "/{profile_id}/moods", status_code=201, response_model=VoiceProfile
)
def create_mood(profile_id: str, mood: FormText, transcript: FormText, wav: WavUpload):
    with profile_repository() as repo:
        return repo.save_mood(
            profile_id,
            None,
            mood=mood,
            transcript=transcript,
            upload=VoiceAudioEditor.read_upload(wav.filename or "", wav.file),
        )


@profile_routes.put("/{profile_id}/moods/{mood_id}", response_model=VoiceProfile)
def update_mood(
    profile_id: str,
    mood_id: str,
    mood: FormText,
    transcript: FormText,
    recipe: Annotated[str | None, Form()] = None,
    wav: Annotated[UploadFile | None, File()] = None,
):
    with profile_repository() as repo:
        return repo.save_mood(
            profile_id,
            mood_id,
            mood=mood,
            transcript=transcript,
            recipe=(
                AudioRecipe.model_validate_json(recipe) if recipe is not None else None
            ),
            upload=(
                VoiceAudioEditor.read_upload(wav.filename or "", wav.file)
                if wav
                else None
            ),
        )


@profile_routes.get("/{profile_id}/moods/{mood_id}/audio")
def mood_audio(profile_id: str, mood_id: str, original: bool = False):
    with profile_repository() as repo:
        voice_mood = repo.get_mood(profile_id, mood_id)
        return FileResponse(
            repo.audio_path(voice_mood, original),
            media_type="audio/wav",
            headers={"Cache-Control": "no-cache"},
        )


@profile_routes.post("/{profile_id}/moods/{mood_id}/preview")
def preview_mood(
    profile_id: str,
    mood_id: str,
    recipe: FormText,
    wav: Annotated[UploadFile | None, File()] = None,
):
    with profile_repository() as repo:
        voice_mood = repo.get_mood(profile_id, mood_id)
        source = (
            io.BytesIO(VoiceAudioEditor.read_upload(wav.filename or "", wav.file))
            if wav
            else repo.audio_path(voice_mood, original=True)
        )
        edited = VoiceAudioEditor.render(
            source, AudioRecipe.model_validate_json(recipe)
        )
        if edited is None and not isinstance(source, io.BytesIO):
            return FileResponse(source, media_type="audio/wav")
        return Response(
            edited if edited is not None else source.getvalue(), media_type="audio/wav"
        )
