import json
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from app.gateway.dictionary import jmdict_gateway
from app.util.exceptions import ServiceError


def test_short_lookup_keeps_distinct_spellings_meanings_and_readings(
    tmp_path, monkeypatch
):
    path = tmp_path / "dictionary.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "term_bank_1.json",
            json.dumps(
                [
                    ["橋", "はし", "", "", 0, ["bridge"]],
                    ["橋", "はし", "", "", 0, ["bridge"]],
                    ["箸", "はし", "", "", 650, ["chopsticks"]],
                    ["かな", "", "", "", 0, ["kana"]],
                    ["語", "ご", "", "", 0, []],
                ]
            ),
        )
    lookup = jmdict_gateway.JmdictGateway(path)
    monkeypatch.setattr(
        lookup, "_get_cutlet", lambda: SimpleNamespace(romaji=lambda text: text)
    )

    entry = lookup.lookup_short("はし")
    assert entry.kanji == "(1): 橋\n(2): 箸"
    assert entry.definition == "(1): bridge\n(2): chopsticks"
    assert entry.hiragana == "はし"
    assert lookup.lookup_short("かな").kanji == "かな"
    assert lookup.lookup_short("missing") is None
    assert lookup.lookup_senses("はし") == ["bridge", "chopsticks"]
    assert lookup.lookup_senses("missing") is None
    assert lookup.lookup_senses("語") == []
    assert lookup.lookup_priority("はし") == 650
    assert lookup.lookup_priority("橋") == 0
    assert lookup.lookup_priority("missing") == 0


def test_lookup_parts_of_speech_decodes_tags_in_sense_order(tmp_path):
    path = tmp_path / "dictionary.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "tag_bank_1.json",
            json.dumps(
                [
                    ["v5u", "partOfSpeech", -3, "Godan verb with 'u' ending", 0],
                    ["vt", "partOfSpeech", -3, "transitive verb", 0],
                    [
                        "exp",
                        "expression",
                        -5,
                        "expressions (phrases, clauses, etc.)",
                        0,
                    ],
                    ["arch", "archaism", -4, "archaic", 0],
                ]
            ),
        )
        archive.writestr(
            "term_bank_1.json",
            json.dumps(
                [
                    ["覆う", "おおう", "v5u vt arch new-tag", "v5", 0, ["to cover"]],
                    ["覆う", "おおう", "vt exp", "", 0, ["to conceal"]],
                    ["語", "ご", "arch new-tag", "", 0, ["word"]],
                    ["無印", "むじるし", "", "", 0, ["unmarked"]],
                ]
            ),
        )

    lookup = jmdict_gateway.JmdictGateway(path)
    labels = [
        "Godan verb with 'u' ending",
        "Transitive verb",
        "Expressions (phrases, clauses, etc.)",
    ]
    assert lookup.lookup_parts_of_speech("覆う") == labels
    assert lookup.lookup_parts_of_speech("おおう") == labels
    assert lookup.lookup_parts_of_speech("語") == []
    assert lookup.lookup_parts_of_speech("無印") == []
    assert lookup.lookup_parts_of_speech("missing") == []


def test_invalid_archive_raises_service_error(tmp_path):
    path = tmp_path / "dictionary.zip"
    path.write_text("not a zip", encoding="utf-8")

    with pytest.raises(ServiceError, match="Could not load JMdict"):
        jmdict_gateway.JmdictGateway(path)
