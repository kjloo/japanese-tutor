from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.service.speech.voice_audio_editor import (
    AudioRecipe,
    VoiceAudioEditor,
    WavUpload,
)
from app.service.speech.voice_profile_repository import (
    ProfileNotFound,
    VoiceProfile,
    VoiceProfileRepository,
)

profile_routes = APIRouter(prefix="/profiles")
learner_routes = APIRouter(prefix="/learner")
WavFile = Annotated[UploadFile, File()]
ImageFile = Annotated[UploadFile, File()]
FormText = Annotated[str, Form()]


class ProfileName(BaseModel):
    name: str | None = None
    japanese_name: str | None = None


@dataclass(frozen=True)
class AudioForm:
    upload: WavUpload | None
    recipe: AudioRecipe | None

    @classmethod
    def parse(cls, wav: UploadFile | None, recipe: str | None = None) -> "AudioForm":
        return cls(
            recipe=(
                AudioRecipe.model_validate_json(recipe) if recipe is not None else None
            ),
            upload=(
                VoiceAudioEditor.read_upload(wav.filename or "", wav.file)
                if wav
                else None
            ),
        )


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
    mood: FormText,
    transcript: FormText,
    wav: WavFile,
    recipe: Annotated[str | None, Form()] = None,
    japanese_name: Annotated[str | None, Form()] = None,
    name: Annotated[str | None, Form()] = None,
):
    with profile_repository() as repo:
        audio = AudioForm.parse(wav, recipe)
        return repo.save_mood(
            None,
            None,
            name=name,
            japanese_name=japanese_name,
            mood=mood,
            transcript=transcript,
            upload=audio.upload,
            recipe=audio.recipe,
        )


def audio_response(reference: bytes | Path, *, headers: dict[str, str] | None = None):
    if isinstance(reference, Path):
        return FileResponse(reference, media_type="audio/wav", headers=headers)
    return Response(reference, media_type="audio/wav", headers=headers)


@profile_routes.post("/preview")
def preview_draft(recipe: FormText, wav: WavFile):
    with profile_repository() as repo:
        audio = AudioForm.parse(wav, recipe)
        return audio_response(
            repo.prepare_audio(None, audio.recipe or AudioRecipe(), audio.upload)
        )


@profile_routes.get("/{profile_id}", response_model=VoiceProfile)
def get_profile(profile_id: str):
    with profile_repository() as repo:
        return repo.get(profile_id)


@profile_routes.put("/{profile_id}", response_model=VoiceProfile)
def rename_profile(profile_id: str, payload: ProfileName):
    with profile_repository() as repo:
        return repo.rename(profile_id, payload.name, payload.japanese_name)


def avatar_response(data: bytes) -> Response:
    return Response(
        data,
        media_type="image/png",
        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
    )


@profile_routes.put("/{profile_id}/avatar", response_model=VoiceProfile)
def save_profile_avatar(profile_id: str, file: ImageFile):
    with profile_repository() as repo:
        return repo.save_profile_avatar(profile_id, file.file)


@profile_routes.get("/{profile_id}/avatar")
def get_profile_avatar(profile_id: str):
    with profile_repository() as repo:
        return avatar_response(repo.read_avatar(profile_id))


@profile_routes.delete("/{profile_id}/avatar", status_code=204)
def delete_profile_avatar(profile_id: str):
    with profile_repository() as repo:
        repo.delete_avatar(profile_id)


@learner_routes.get("/avatar/status")
def learner_avatar_status() -> dict[str, bool]:
    with profile_repository() as repo:
        return {"has_avatar": repo.learner_has_avatar()}


@learner_routes.put("/avatar")
def save_learner_avatar(file: ImageFile) -> dict[str, bool]:
    with profile_repository() as repo:
        repo.save_learner_avatar(file.file)
        return {"has_avatar": True}


@learner_routes.get("/avatar")
def get_learner_avatar():
    with profile_repository() as repo:
        return avatar_response(repo.read_avatar())


@learner_routes.delete("/avatar", status_code=204)
def delete_learner_avatar():
    with profile_repository() as repo:
        repo.delete_avatar()


@profile_routes.post(
    "/{profile_id}/moods", status_code=201, response_model=VoiceProfile
)
def create_mood(
    profile_id: str,
    mood: FormText,
    transcript: FormText,
    wav: WavFile,
    recipe: Annotated[str | None, Form()] = None,
):
    with profile_repository() as repo:
        audio = AudioForm.parse(wav, recipe)
        return repo.save_mood(
            profile_id,
            None,
            mood=mood,
            transcript=transcript,
            upload=audio.upload,
            recipe=audio.recipe,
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
        audio = AudioForm.parse(wav, recipe)
        return repo.save_mood(
            profile_id,
            mood_id,
            mood=mood,
            transcript=transcript,
            recipe=audio.recipe,
            upload=audio.upload,
        )


@profile_routes.get("/{profile_id}/moods/{mood_id}/audio")
def mood_audio(profile_id: str, mood_id: str, original: bool = False):
    with profile_repository() as repo:
        voice_mood = repo.get_mood(profile_id, mood_id)
        return audio_response(
            repo.audio_source(voice_mood, original),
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
        audio = AudioForm.parse(wav, recipe)
        reference = repo.prepare_audio(
            voice_mood, audio.recipe or AudioRecipe(), audio.upload
        )
        return audio_response(reference)
