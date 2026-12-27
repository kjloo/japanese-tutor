import json
from copy import deepcopy
from unittest.mock import patch

import pytest

from app.model.llm.tutor_chat import JLPTLevel, TutorMode, TutorRegister
from app.service.llm import tutor_lesson_service
from app.util.exceptions import ServiceError

MESSAGES = [
    {"role": "assistant", "content": "行くよ。"},
    {"role": "user", "content": "昨日は何を見た？"},
    {
        "role": "assistant",
        "content": "えっ、『となりのトトロ』を見たよ。わくわくした！",
    },
]
LESSON = {
    "context": "The speaker is excited about a film.",
    "sentences": [
        {
            "sentence": "えっ、『となりのトトロ』を見たよ。",
            "reading": "えっ、『となりのトトロ』をみたよ。",
            "translation": "Oh, I watched My Neighbor Totoro.",
            "explanation": "Uses the casual past of 「見る」.",
        },
        {
            "sentence": "わくわくした！",
            "reading": "",
            "translation": "I was excited!",
            "explanation": "Uses the casual past of 「する」.",
        },
    ],
    "grammar": [
        {
            "point": "よ",
            "meaning": "Sentence-final particle",
            "usage": "Adds emphasis or presents information to the listener.",
        }
    ],
    "expressions": [
        {
            "expression": "わくわく",
            "reading": "",
            "meaning": "excited",
            "nuance": "Happy anticipation.",
        }
    ],
}


def explain():
    return tutor_lesson_service.explain(
        MESSAGES,
        JLPTLevel.N3,
        TutorRegister.CASUAL,
        TutorMode.VOCABULARY,
        target_item="わくわく",
        max_tokens=700,
    )


@patch.object(tutor_lesson_service.llm_gateway, "chat")
def test_explain_passes_context_and_teaching_instructions_to_gateway(chat):
    chat.return_value = (
        f"<think>private reasoning</think>\n```json\n{json.dumps(LESSON)}\n```"
    )

    assert explain() == LESSON

    (history,) = chat.call_args.args
    assert chat.call_args.kwargs == {"max_tokens": 700}
    assert history[0]["role"] == "system"
    prompt = history[0]["content"]
    for instruction in (
        "interjections",
        "onomatopoeia",
        "media",
        "cultural references",
        "expressions",
        "English",
        "exactly one entry per numbered sentence",
        "in order",
        'empty string ("")',
        "no kanji",
    ):
        assert instruction in prompt
    schema_example = json.loads(prompt.split("Example response:\n", 1)[1])
    assert schema_example.keys() == LESSON.keys()
    for section in ("sentences", "grammar", "expressions"):
        assert schema_example[section][0].keys() == LESSON[section][0].keys()
    assert history[-1]["role"] == "user"
    request = history[-1]["content"]
    assert all(setting in request for setting in ("N3", "casual", "vocabulary"))
    background, selected = request.split(
        "Selected Conversation Partner reply to explain:\n"
    )
    assert "Conversation context (earlier turns, for background only" in background
    assert all(message["content"] in background for message in MESSAGES[:-1])
    assert selected == "1. えっ、『となりのトトロ』を見たよ。\n2. わくわくした！"


@pytest.mark.parametrize(
    "result",
    [
        None,
        " \n ",
        "<think>hidden</think>",
        "Plain explanation.",
        "[]",
        '{"context":"incomplete"}',
    ],
)
@patch.object(tutor_lesson_service.llm_gateway, "chat")
def test_explain_never_returns_unstructured_or_empty_output(chat, result):
    chat.return_value = result

    with pytest.raises(
        ServiceError, match="did not meet grounding/quality checks after retries"
    ):
        explain()

    assert chat.call_count == 3
    retry_prompt = chat.call_args.args[0][-1]["content"]
    expected = (
        "empty"
        if not result or result in (" \n ", "<think>hidden</think>")
        else "JSON object"
    )
    assert expected in retry_prompt


@pytest.mark.parametrize(
    "section, index, field, value, feedback",
    [
        ("context", None, "", "对方提议在公园里玩。", "context"),
        ("context", None, "", "Context: 对方提议在公园里玩。", "context"),
        (
            "context",
            None,
            "",
            "Context: 「对方提议在公园里玩，同时询问对方携带什么。」",
            "context",
        ),
        ("sentences", 0, "sentence", "行くよ。", "sentence 1"),
        ("sentences", 0, "sentence", MESSAGES[-1]["content"], "sentence 1"),
        ("sentences", 1, "translation", " ", "translation"),
        ("sentences", 1, "explanation", "非常兴奋。", "explanation"),
        ("grammar", 0, "point", "〜たら", "Grammar item 1"),
        ("grammar", 0, "usage", "提高语气。", "usage"),
        ("expressions", 0, "expression", "行くよ", "Expression item 1"),
        ("expressions", 0, "nuance", "", "nuance"),
    ],
)
@patch.object(tutor_lesson_service.llm_gateway, "chat")
def test_explain_retries_with_specific_feedback(
    chat, section, index, field, value, feedback
):
    invalid = deepcopy(LESSON)
    if index is None:
        invalid[section] = value
    else:
        invalid[section][index][field] = value
    chat.side_effect = [json.dumps(invalid), json.dumps(LESSON)]

    assert explain() == LESSON
    assert chat.call_count == 2
    assert (
        feedback in chat.call_args.args[0][-1]["content"].split("Retry feedback: ")[1]
    )


@pytest.mark.parametrize(
    "invalid_sentences", [[LESSON["sentences"][0]], list(reversed(LESSON["sentences"]))]
)
@patch.object(tutor_lesson_service.llm_gateway, "chat")
def test_explain_rejects_missing_or_reordered_sentences_after_three_attempts(
    chat, invalid_sentences
):
    chat.return_value = json.dumps({**LESSON, "sentences": invalid_sentences})

    with pytest.raises(
        ServiceError, match="did not meet grounding/quality checks after retries"
    ):
        explain()

    assert chat.call_count == 3


@patch.object(tutor_lesson_service.llm_gateway, "chat")
def test_explain_accepts_normalized_sentences_and_quoted_japanese_in_english(chat):
    lesson = deepcopy(LESSON)
    lesson["context"] = "The speaker uses 「わくわく」 to express excitement."
    lesson["sentences"][1]["sentence"] = "わくわくした !"
    lesson["grammar"][0]["point"] = "〜よ。"
    chat.return_value = json.dumps(lesson)

    assert explain()["sentences"] == LESSON["sentences"]


@patch.object(tutor_lesson_service.llm_gateway, "chat")
def test_explain_uses_dictionary_readings_and_corrects_the_final_particle_note(chat):
    lesson = deepcopy(LESSON)
    lesson["sentences"][0]["reading"] = "incorrect reading"
    lesson["sentences"][1]["reading"] = "わくわくした！"
    lesson["expressions"][0]["reading"] = "わくわく"
    lesson["grammar"][0]["meaning"] = "Let's do it"
    lesson["grammar"][0]["usage"] = "The casual volitional."
    chat.return_value = json.dumps(lesson)

    assert explain() == LESSON
