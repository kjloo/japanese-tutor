from dataclasses import dataclass, fields

from app.model.frequency.word_entry import WordEntry
from app.model.japanese_content import JapaneseContent


@dataclass(kw_only=True)
class AnkiValues:
    """
    Class to hold Anki values for card creation.
    """

    audio: str | None = None
    conjugation: str | None = None
    definition: str | None = None
    explanation: str | None = None
    hiragana: str | None = None
    kanji: str | None = None
    part_of_speech: str | None = None
    pitch_accent: str | None = None
    romaji: str | None = None
    sentence: str | None = None
    sentence_audio: str | None = None
    sentence_furigana: str | None = None
    translation: str | None = None

    @classmethod
    def from_word_entry(
        cls, entry: WordEntry, example: JapaneseContent | None = None
    ) -> "AnkiValues":
        definition = entry.definition
        return cls(
            kanji=definition.kanji if definition else entry.word,
            definition=definition.definition if definition else None,
            hiragana=definition.hiragana if definition else None,
            romaji=definition.romaji if definition else None,
            sentence=example.sentence if example else None,
        )

    def to_dict(self) -> dict[str, str]:
        """
        Convert the Anki values to a dictionary using the class attributes.
        """
        return {
            attr: value
            for attr in self.attributes()
            if (value := getattr(self, attr)) is not None
        }

    @staticmethod
    def attributes() -> list[str]:
        """
        Return the list of available fields in display order.
        """
        return [field.name for field in fields(AnkiValues)]
