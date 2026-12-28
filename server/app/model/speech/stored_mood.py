from app.model.speech.voice_mood import VoiceMood


class StoredMood(VoiceMood):
    original: str
    reference: str
