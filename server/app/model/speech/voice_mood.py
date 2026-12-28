from pydantic import BaseModel, Field

from app.service.speech.voice_audio_editor import AudioRecipe


class VoiceMood(BaseModel):
    id: str
    mood: str
    transcript: str
    recipe: AudioRecipe = Field(default_factory=AudioRecipe)
