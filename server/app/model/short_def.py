from collections.abc import Iterable


def format_values(values: Iterable[str]) -> str:
    distinct = list(dict.fromkeys(values))
    if len(distinct) <= 1:
        return distinct[0] if distinct else ""
    return "\n".join(f"({i}): {value}" for i, value in enumerate(distinct, 1))


class ShortDef:
    def __init__(
        self,
        definition: str,
        kanji: str,
        hiragana: str,
        romaji: str,
        *,
        alternative_readings: tuple[str, str] | None = None,
    ):
        self.definition = definition
        self.kanji = kanji
        self.hiragana = hiragana
        self.romaji = romaji
        self.alternative_readings = alternative_readings

    def to_dict(self, *, include_alternatives: bool = False):
        hiragana, romaji = (
            self.alternative_readings
            if include_alternatives and self.alternative_readings
            else (self.hiragana, self.romaji)
        )
        return {
            "definition": self.definition,
            "kanji": self.kanji,
            "hiragana": hiragana,
            "romaji": romaji,
        }
