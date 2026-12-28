from abc import abstractmethod
from collections.abc import Iterable

from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent


class SourceContent:
    def __init__(self, name: str):
        self.name = name

    def get_name(self) -> str:
        return self.name

    @abstractmethod
    def parse_file(self) -> list[JapaneseContent]:
        pass

    def download_media(self, entries: Iterable[WordEntry]) -> None:
        pass
