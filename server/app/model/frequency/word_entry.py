from collections.abc import Callable
from dataclasses import dataclass, field

from app.model.content.audio_clip import AudioClip
from app.model.japanese_content import JapaneseContent
from app.model.short_def import ShortDef


@dataclass
class WordEntry:
    word: str
    definition: ShortDef | None = None
    content: list[JapaneseContent] = field(default_factory=list)

    @property
    def frequency(self) -> int:
        return len(self.content)

    def add_occurrence(self, occurrence: JapaneseContent) -> None:
        self.content.append(occurrence)

    def _summary(self, *, include_alternatives: bool = False) -> dict:
        return {
            "frequency": self.frequency,
            "definition": (
                self.definition.to_dict(include_alternatives=include_alternatives)
                if self.definition
                else False
            ),
        }

    def to_word_check_dict(self) -> dict:
        return {"word": self.word, **self._summary(include_alternatives=True)}

    def to_dict(self, audio_label: Callable[[AudioClip], str] | None = None) -> dict:
        return {
            **self._summary(),
            "content": [entry.to_dict(audio_label) for entry in self.content],
        }

    def to_export_dict(
        self, audio_label: Callable[[AudioClip], str] | None = None
    ) -> dict:
        return {
            **self._summary(),
            "sentences": [entry.to_dict(audio_label) for entry in self.content],
        }
