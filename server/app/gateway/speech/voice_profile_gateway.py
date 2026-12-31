from abc import ABC, abstractmethod

from app.model.speech.stored_profile import StoredProfile


class VoiceProfileGateway(ABC):
    @abstractmethod
    def list_profiles(self) -> list[StoredProfile]:
        pass

    @abstractmethod
    def get_profile(self, profile_id: str) -> StoredProfile | None:
        pass

    @abstractmethod
    def get_profile_by_name(self, name: str) -> StoredProfile | None:
        """Return the profile with the exact name, if present."""

    @abstractmethod
    def save_profile(self, profile: StoredProfile) -> StoredProfile:
        """Persist by ID, raising VoiceProfileNameConflict for a duplicate name."""

    @abstractmethod
    def delete_profile(self, profile_id: str) -> None:
        """Delete by ID if present."""
