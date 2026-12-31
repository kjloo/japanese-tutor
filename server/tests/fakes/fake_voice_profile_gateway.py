from app.gateway.speech.voice_profile_gateway import VoiceProfileGateway
from app.gateway.speech.voice_profile_name_conflict import VoiceProfileNameConflict
from app.model.speech.stored_profile import StoredProfile


class FakeVoiceProfileGateway(VoiceProfileGateway):
    def __init__(self):
        self._profiles: dict[str, StoredProfile] = {}

    def list_profiles(self) -> list[StoredProfile]:
        return [profile.model_copy(deep=True) for profile in self._profiles.values()]

    def get_profile(self, profile_id: str) -> StoredProfile | None:
        profile = self._profiles.get(profile_id)
        return profile.model_copy(deep=True) if profile is not None else None

    def get_profile_by_name(self, name: str) -> StoredProfile | None:
        for profile in self._profiles.values():
            if profile.name == name:
                return profile.model_copy(deep=True)
        return None

    def save_profile(self, profile: StoredProfile) -> StoredProfile:
        if profile.name and any(
            current.id != profile.id and current.name == profile.name
            for current in self._profiles.values()
        ):
            raise VoiceProfileNameConflict("That profile name is already in use.")
        stored = profile.model_copy(
            deep=True, update={"has_avatar": profile.avatar is not None}
        )
        self._profiles[profile.id] = stored
        return stored.model_copy(deep=True)

    def delete_profile(self, profile_id: str) -> None:
        self._profiles.pop(profile_id, None)
