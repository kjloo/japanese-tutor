from pydantic import Field

from app.model.speech.stored_mood import StoredMood
from app.model.speech.voice_profile import VoiceProfile


class StoredProfile(VoiceProfile):
    moods: list[StoredMood] = Field(default_factory=list)
    avatar: str | None = None
