import pytest

from app.model.morphology.morph_token import MorphToken
from app.service.speech.sentence_words_service import (
    content_word_forms,
    extract_words,
    lookup_single_token,
    select_word,
)
from tests.fakes.fake_morphology_gateway import FakeMorphologyGateway


def test_extract_words_normalizes_and_deduplicates_content_words():
    assert extract_words("ﾊﾟﾝを食べた。パンを食べる。") == ["パン", "食べる"]


@pytest.mark.parametrize("text", ["", " \t　", "。"])
def test_extract_words_returns_no_words_without_content(text):
    assert extract_words(text) == []


def test_content_word_forms_preserves_original_spelling_and_inflection():
    bread = MorphToken("パン", part_of_speech="名詞")
    verb = MorphToken("食べ", base_form="食べる", part_of_speech="動詞")
    gateway = FakeMorphologyGateway(
        {
            "パン 食べた": [
                bread,
                MorphToken(
                    "食べ", whitespace=" ", base_form="食べる", part_of_speech="動詞"
                ),
                MorphToken("た", part_of_speech="助動詞"),
            ],
            "食べた": [verb, MorphToken("た", part_of_speech="助動詞")],
        }
    )

    forms = content_word_forms("ﾊﾟﾝ 食べた", gateway=gateway)
    assert forms["パン"] == (bread, "ﾊﾟﾝ")
    assert forms["食べる"][1] == "食べた"
    assert select_word(None, forms, gateway=gateway) == "パン"
    assert select_word("食べた", forms, gateway=gateway) == "食べる"
    assert select_word("食べた", {}, gateway=gateway) == "食べる"
    assert select_word("パン 食べた", forms, gateway=gateway) == "パン 食べた"
    assert select_word(None, {}, gateway=gateway) is None


def test_lookup_single_token_rejects_empty_and_multi_token_inputs():
    noun = MorphToken("猫", part_of_speech="名詞")
    punctuation = MorphToken("。")
    gateway = FakeMorphologyGateway({"猫": [noun], "猫。": [noun, punctuation]})

    assert lookup_single_token("猫", gateway=gateway) is noun
    assert lookup_single_token("", gateway=gateway) is None
    assert lookup_single_token("猫。", gateway=gateway) is None
