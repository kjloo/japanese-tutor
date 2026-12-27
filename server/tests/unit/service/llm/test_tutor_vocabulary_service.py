import pytest

from app.model.llm.tutor_chat import JLPTLevel
from app.service.llm.tutor_vocabulary_service import analyze_n_plus_one


def test_inflected_words_match_known_lemmas_without_counting_repeats():
    result = analyze_n_plus_one(
        "行った。食べた。楽しかった。もう一度行った。",
        {"行く", "食べる", "楽しい", "もう", "一度"},
        [],
    )

    assert result.content_words[:3] == ["行く", "食べる", "楽しい"]
    assert result.content_words.count("行く") == 1
    assert result.known_used == result.content_words
    assert result.unknown_words == []
    assert result.is_n_plus_one


def test_ignores_numerals_pronouns_and_grammatical_words():
    result = analyze_n_plus_one(
        "これは何ですか？ どこにありますか？ １２です。", [], []
    )

    assert result.content_words == []
    assert result.unknown_words == []
    assert result.max_new_words == 2
    assert result.is_n_plus_one


def test_common_n5_words_and_grammatical_expressions_do_not_spend_budget():
    analysis = analyze_n_plus_one(
        "おはようございます。ありがとうございます。行く。忘れるかもしれない。",
        [],
        [],
        jlpt_level=JLPTLevel.N5,
    )

    assert {"行く", "忘れる"} <= set(analysis.level_familiar_used)
    assert not {"ござる", "御座る", "しれる", "知れる"} & set(analysis.content_words)
    assert analysis.unknown_words == []


def test_target_and_learner_words_do_not_use_extra_vocabulary_budget():
    result = analyze_n_plus_one(
        "駅で財布の忘れ物を見つけたよ。",
        ["駅", "見つける"],
        ["財布を見なかった？"],
        "忘れ物",
    )

    assert result.content_words == ["駅", "財布", "忘れ物", "見つける"]
    assert result.known_used == ["駅", "見つける"]
    assert result.unknown_words == []
    assert result.max_new_words == 2
    assert result.is_n_plus_one


@pytest.mark.parametrize(
    ("level", "unknown"),
    [
        (JLPTLevel.N5, ["迅速", "インフラ", "逆説", "瑕疵"]),
        (JLPTLevel.N4, ["インフラ", "逆説", "瑕疵"]),
        (JLPTLevel.N3, ["逆説", "瑕疵"]),
        (JLPTLevel.N2, ["瑕疵"]),
        (JLPTLevel.N1, []),
    ],
)
def test_selected_level_changes_frequency_based_familiarity(level, unknown):
    result = analyze_n_plus_one(
        "駅、迅速、インフラ、逆説、瑕疵。", [], [], jlpt_level=level
    )

    assert result.known_used == []
    assert result.unknown_words == unknown
    assert result.level_familiar_used == [
        word
        for word in ["駅", "迅速", "インフラ", "逆説", "瑕疵"]
        if word not in unknown
    ]


def test_sparse_n3_list_allows_two_less_common_words_but_not_three():
    reply = "駅で連絡して資料を確認した。忖度、稟議、改竄。"
    result = analyze_n_plus_one(reply, [], [], jlpt_level=JLPTLevel.N3)
    assert result.level_familiar_used == ["駅", "連絡", "資料", "確認"]
    assert result.unknown_words == ["忖度", "稟議", "改竄"]
    assert not result.is_n_plus_one

    result = analyze_n_plus_one(reply, ["稟議"], [], jlpt_level=JLPTLevel.N3)
    assert result.known_used == ["稟議"]
    assert result.unknown_words == ["忖度", "改竄"]
    assert result.max_new_words == 2
    assert result.is_n_plus_one


def test_grammar_target_allows_one_extra_word():
    result = analyze_n_plus_one(
        "稟議を読んでもいいですか？",
        ["読む"],
        [],
        "〜てもいいですか",
    )

    assert result.unknown_words == ["稟議"]
    assert result.max_new_words == 2
    assert result.is_n_plus_one
