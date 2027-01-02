import json
import zipfile
from collections.abc import Iterable
from pathlib import Path

import cutlet

from app.gateway.dictionary.dictionary_gateway import DictionaryGateway
from app.model.short_def import ShortDef, format_values
from app.module.paths_module import UNIDIC_DIR
from app.util.exceptions import ServiceError


class JmdictGateway(DictionaryGateway):
    def __init__(self, input_file: str | Path):
        self._cutlet: cutlet.Cutlet | None = None
        try:
            with zipfile.ZipFile(input_file) as archive:
                self._entries = self._load_dictionary(archive)
                self._parts_of_speech = self._load_parts_of_speech(archive)
        except (OSError, zipfile.BadZipFile, UnicodeError, json.JSONDecodeError) as exc:
            raise ServiceError("Could not load JMdict") from exc

    def _get_cutlet(self) -> cutlet.Cutlet:
        if self._cutlet is None:
            self._cutlet = cutlet.Cutlet(mecab_args=f"-r /dev/null -d {UNIDIC_DIR}")
        return self._cutlet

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
                for entry in self._entries.get(word, [])
                for code in entry[2].split()
                if code in self._parts_of_speech
            )
        )

    @staticmethod
    def _senses(entries: Iterable[list]) -> list[str]:
        return list(dict.fromkeys("; ".join(entry[5]) for entry in entries if entry[5]))

    def lookup_senses(self, word: str) -> list[str] | None:
        entries = self._entries.get(word)
        return self._senses(entries) if entries is not None else None

    def lookup_priority(self, word: str) -> int:
        return max((entry[4] for entry in self._entries.get(word, ())), default=0)

    def lookup_short(self, word: str) -> ShortDef | None:
        definitions = self._entries.get(word)
        if not definitions:
            return None
        readings = list(dict.fromkeys(d[1] or d[0] for d in definitions))
        katsu = self._get_cutlet()
        romanizations = [
            katsu.romaji(reading).lower().replace(" ", "") for reading in readings
        ]
        return ShortDef(
            definition=format_values(self._senses(definitions)),
            kanji=format_values(d[0] for d in definitions),
            hiragana=readings[0],
            romaji=romanizations[0],
            alternative_readings=(
                (format_values(readings), format_values(romanizations))
                if len(readings) > 1
                else None
            ),
        )
