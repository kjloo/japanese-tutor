from abc import ABC, abstractmethod


class S3Gateway(ABC):
    """Object storage keyed by relative, slash-separated names."""

    @abstractmethod
    def put_object(
        self, key: str, data: bytes, *, content_type: str | None = None
    ) -> None:
        pass

    @abstractmethod
    def get_object(self, key: str) -> bytes:
        """Return object bytes or raise S3ObjectNotFoundError."""

    @abstractmethod
    def delete_object(self, key: str) -> None:
        """Remove an object if it exists."""

    @abstractmethod
    def object_exists(self, key: str) -> bool:
        pass
