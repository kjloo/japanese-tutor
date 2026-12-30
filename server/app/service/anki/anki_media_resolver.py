from abc import ABC, abstractmethod


class AnkiMediaResolver(ABC):
    @abstractmethod
    def resolve(self, reference: str) -> tuple[str, bytes]:
        """Return the filename and bytes for a trusted recording reference."""
        raise NotImplementedError
