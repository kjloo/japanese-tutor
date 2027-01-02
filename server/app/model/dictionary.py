import json
import zipfile
from collections.abc import Iterable

import cutlet

from app.model.short_def import ShortDef
from app.module.paths_module import UNIDIC_DIR

katsu: cutlet.Cutlet = None


def _get_katsu():
    """
    Returns a Cutlet instance for text processing.
    """
    global katsu
    if not katsu:
        katsu = cutlet.Cutlet(mecab_args=f"-r /dev/null -d {UNIDIC_DIR}")
    return katsu


def _format_values(values: Iterable[str]) -> str:
    distinct = list(dict.fromkeys(values))
    if len(distinct) <= 1:
        return distinct[0] if distinct else ""
    return "\n".join(f"({i}): {value}" for i, value in enumerate(distinct, 1))


class Dictionary:
    def __init__(self, input_file: str):
        with zipfile.ZipFile(input_file) as archive:
            self.dictionary = self._load_dictionary(archive)
            self._parts_of_speech = self._load_parts_of_speech(archive)

    def _load_dictionary(self, archive: zipfile.ZipFile) -> dict:
        output_map = {}

        result = []
        for file in archive.namelist():
            if file.startswith("term"):
                with archive.open(file) as f:
                    data = f.read()
                    d = json.loads(data.decode("utf-8"))
                    result.extend(d)

        for entry in result:
            if entry[0] in output_map:
                output_map[entry[0]].append(entry)
            else:
                # Using headword as key for finding the dictionary entry
                output_map[entry[0]] = [entry]
            if entry[1] in output_map:
                output_map[entry[1]].append(entry)
            else:
                # Add hiragana keys
                output_map[entry[1]] = [entry]

        return output_map

    def _load_parts_of_speech(self, archive: zipfile.ZipFile) -> dict[str, str]:
        labels = {}
        for file in archive.namelist():
            if not file.startswith("tag_bank_"):
                continue
            with archive.open(file) as tags:
                for code, category, _, label, _ in json.load(tags):
                    if label and (category == "partOfSpeech" or code == "exp"):
                        labels[code] = (
                            "Noun" if code == "n" else label[0].upper() + label[1:]
                        )
        return labels

    def lookup_parts_of_speech(self, word: str) -> list[str]:
        return list(
            dict.fromkeys(
                self._parts_of_speech[code]
                for entry in self.dictionary.get(word, [])
                for code in entry[2].split()
                if code in self._parts_of_speech
            )
        )

    def lookup_senses(self, word: str) -> list[str]:
        return list(
            dict.fromkeys(
                "; ".join(d[5]) for d in self.dictionary.get(word, []) if d[5]
            )
        )

    def short_lookup(self, word: str) -> ShortDef | None:
        definitions = self.dictionary.get(word, [])
        if len(definitions) == 0:
            return None
        readings = list(dict.fromkeys(d[1] or d[0] for d in definitions))
        katsu = _get_katsu()
        romanizations = [
            katsu.romaji(reading).lower().replace(" ", "") for reading in readings
        ]
        return ShortDef(
            definition=_format_values(self.lookup_senses(word)),
            kanji=_format_values(d[0] for d in definitions),
            hiragana=readings[0],
            romaji=romanizations[0],
            alternative_readings=(
                (_format_values(readings), _format_values(romanizations))
                if len(readings) > 1
                else None
            ),
        )
