from abc import ABC, abstractmethod

from app.model.speech.transcription import Transcription


class STTProvider(ABC):
    """
    Abstract base class for STT providers.
    Defines the interface that all STT implementations must follow.
    """

    @abstractmethod
    def transcribe(self, audio: bytes, media_type: str) -> Transcription:
        """
        Transcribe Japanese speech.

        :param audio: The encoded audio file, as recorded.
        :param media_type: Its MIME type, e.g. "audio/webm".
        :return: The transcript, with empty text if there was no speech.
        :raises TranscriptionError: If the audio or the provider is unusable.
        """

    @abstractmethod
    def get_provider_name(self) -> str:
        """
        Get the name of the provider.

        :return: Provider name (e.g., "faster-whisper").
        """
