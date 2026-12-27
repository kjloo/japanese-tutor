import pytest

from app.form.llm.tutor_chat_form import TutorChatForm
from app.model.llm.tutor_chat import JLPTLevel, TutorMode, TutorRegister

MESSAGES = [{"role": "user", "content": "こんにちは"}]


def test_defaults():
    form = TutorChatForm({"messages": MESSAGES})

    assert form.messages == MESSAGES
    assert form.jlpt_level is JLPTLevel.N5
    assert form.register is TutorRegister.CASUAL
    assert form.mode is TutorMode.EVERYDAY
    assert form.target_item is None
    assert form.partner_name is None
    assert form.known_words is None
    assert form.max_tokens == 1000


def test_normalizes_optional_text():
    form = TutorChatForm(
        {
            "messages": MESSAGES,
            "target_item": "  忘れ物  ",
            "partner_name": "  さくら  ",
            "known_words": [" 駅 ", "", "駅", "行く"],
        }
    )
    assert form.target_item == "忘れ物"
    assert form.partner_name == "さくら"
    assert form.known_words == ["駅", "行く"]
    assert (
        TutorChatForm(
            {"messages": MESSAGES, "target_item": " ", "known_words": []}
        ).known_words
        == []
    )
    assert TutorChatForm({"messages": MESSAGES, "target_item": " "}).target_item is None


@pytest.mark.parametrize("value", [None, "", "   "])
def test_blank_partner_name_is_optional(value):
    assert (
        TutorChatForm({"messages": MESSAGES, "partner_name": value}).partner_name
        is None
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("messages", None),
        ("messages", []),
        ("messages", ["こんにちは"]),
        ("messages", [{"role": "system", "content": "こんにちは"}]),
        ("messages", [{"role": "assistant", "content": "こんにちは"}]),
        ("messages", [{"role": "user", "content": " "}]),
        ("messages", [{"role": "user", "content": 42}]),
        ("jlpt_level", "N6"),
        ("register", "business"),
        ("mode", "mining"),
        ("known_words", "駅"),
        ("known_words", ["駅", 42]),
        ("known_words", None),
        ("target_item", []),
        ("partner_name", []),
        ("partner_name", "あ" * 101),
        ("max_tokens", 0),
        ("max_tokens", "1000"),
        ("max_tokens", True),
    ],
)
def test_rejects_invalid_fields(field, value):
    with pytest.raises(ValueError, match=field):
        TutorChatForm({"messages": MESSAGES, field: value})
