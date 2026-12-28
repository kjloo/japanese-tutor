from abc import ABC, abstractmethod
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import BinaryIO

from app.model.content.media_asset import MediaAsset

AudioExtraction = Callable[[str, str], AbstractContextManager[BinaryIO | None]]


class MediaGateway(ABC):
    @abstractmethod
    def open_audio(
        self, source: MediaAsset, offset: str
    ) -> AbstractContextManager[AudioExtraction]: ...

    @abstractmethod
    def convert_subtitles(self, source: MediaAsset) -> MediaAsset: ...
