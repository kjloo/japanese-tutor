from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.model.content.audio_clip import AudioClip
from app.model.content.source_content import SourceContent
from app.model.content.video_content import VideoContent
from app.model.frequency.word_entry import WordEntry


class MiningStorageGateway(ABC):
    @property
    @abstractmethod
    def source_content(self) -> Sequence[SourceContent]: ...

    @abstractmethod
    def get_video_by_name(self, name: str) -> VideoContent: ...

    @abstractmethod
    def write_output(self, source: str, entries: dict[str, WordEntry]) -> None: ...

    @abstractmethod
    def audio_label(self, clip: AudioClip) -> str: ...
