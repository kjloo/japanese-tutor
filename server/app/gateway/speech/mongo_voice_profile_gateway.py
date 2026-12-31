from mongoengine import NotUniqueError

from app.gateway.speech.voice_profile_gateway import VoiceProfileGateway
from app.gateway.speech.voice_profile_name_conflict import VoiceProfileNameConflict
from app.model.speech.stored_mood import StoredMood
from app.model.speech.stored_profile import StoredProfile
from app.model.speech.voice_mood_document import VoiceMoodDocument
from app.model.speech.voice_profile_document import VoiceProfileDocument


class MongoVoiceProfileGateway(VoiceProfileGateway):
    def __init__(self):
        self._indexes_ready = False

    @staticmethod
    def _to_profile(document: VoiceProfileDocument) -> StoredProfile:
        return StoredProfile(
            id=document.id,
            name=document.name,
            japanese_name=document.japanese_name,
            avatar=document.avatar,
            has_avatar=document.avatar is not None,
            moods=[
                StoredMood.model_validate(dict(mood.to_mongo()))
                for mood in document.moods
            ],
        )

    def list_profiles(self) -> list[StoredProfile]:
        return [self._to_profile(document) for document in VoiceProfileDocument.objects]

    def get_profile(self, profile_id: str) -> StoredProfile | None:
        document = VoiceProfileDocument.objects(id=profile_id).first()
        return self._to_profile(document) if document is not None else None

    def get_profile_by_name(self, name: str) -> StoredProfile | None:
        document = VoiceProfileDocument.objects(name=name).first()
        return self._to_profile(document) if document is not None else None

    def save_profile(self, profile: StoredProfile) -> StoredProfile:
        document = VoiceProfileDocument(
            id=profile.id,
            name=profile.name,
            japanese_name=profile.japanese_name,
            avatar=profile.avatar,
            moods=[VoiceMoodDocument(**mood.model_dump()) for mood in profile.moods],
        )
        try:
            if not self._indexes_ready:
                VoiceProfileDocument.ensure_indexes()
                self._indexes_ready = True
            document.save()
        except NotUniqueError as exc:
            raise VoiceProfileNameConflict(
                "That profile name is already in use."
            ) from exc
        return self._to_profile(document)

    def delete_profile(self, profile_id: str) -> None:
        VoiceProfileDocument.objects(id=profile_id).delete()
