from pydantic import BaseModel, Field

from app.model.speech.voice_mood import VoiceMood


class VoiceProfile(BaseModel):
    id: str
    name: str = ""
    japanese_name: str = ""
    has_avatar: bool = False
    moods: list[VoiceMood] = Field(default_factory=list)
