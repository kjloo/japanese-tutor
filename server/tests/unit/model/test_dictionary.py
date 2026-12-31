from types import SimpleNamespace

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
