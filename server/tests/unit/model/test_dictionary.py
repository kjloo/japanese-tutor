import json
from types import SimpleNamespace
from zipfile import ZipFile

from app.model import dictionary


def test_short_lookup_keeps_distinct_spellings_meanings_and_readings(monkeypatch):
    lookup = dictionary.Dictionary.__new__(dictionary.Dictionary)
    lookup.dictionary = {
        "はし": [
            ["橋", "はし", "", "", 0, ["bridge"]],
            ["橋", "はし", "", "", 0, ["bridge"]],
            ["箸", "はし", "", "", 0, ["chopsticks"]],
        ],
        "かな": [["かな", "", "", "", 0, ["kana"]]],
    }
    monkeypatch.setattr(
        dictionary, "_get_katsu", lambda: SimpleNamespace(romaji=lambda text: text)
    )

    entry = lookup.short_lookup("はし")
    assert entry.kanji == "(1): 橋\n(2): 箸"
    assert entry.definition == "(1): bridge\n(2): chopsticks"
    assert entry.hiragana == "はし"
    assert lookup.short_lookup("かな").kanji == "かな"
    assert lookup.short_lookup("missing") is None
    assert lookup.lookup_senses("はし") == ["bridge", "chopsticks"]
    assert lookup.lookup_senses("missing") == []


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

    lookup = dictionary.Dictionary(str(path))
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
