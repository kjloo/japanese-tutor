from contextlib import AbstractContextManager
from typing import BinaryIO, Protocol


class MediaAsset(Protocol):
    """A named binary asset whose streams support seeking by byte offset."""

    @property
    def name(self) -> str: ...

    def size(self) -> int: ...

    def open(self) -> AbstractContextManager[BinaryIO]: ...
