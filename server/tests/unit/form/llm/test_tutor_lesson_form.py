import pytest

from app.form.llm.tutor_lesson_form import TutorLessonForm
from app.model.llm.tutor_chat import JLPTLevel, TutorMode, TutorRegister

REPLY = {"role": "assistant", "content": " えっ、ほんと？ "}


def test_lesson_accepts_a_conversation_ending_in_a_partner_reply():
    messages = [{"role": "user", "content": "知ってる？"}, REPLY]
    form = TutorLessonForm({"messages": messages})

    assert form.messages == messages
    assert form.jlpt_level is JLPTLevel.N5
    assert form.register is TutorRegister.CASUAL
    assert form.mode is TutorMode.EVERYDAY
    assert form.target_item is None
    assert form.max_tokens == 1200


def test_lesson_accepts_explicit_study_settings():
    form = TutorLessonForm(
        {
            "messages": [REPLY],
            "jlpt_level": "N3",
            "register": "professional",
            "mode": "grammar",
            "target_item": " そう ",
            "max_tokens": 750,
        }
    )

    assert form.jlpt_level is JLPTLevel.N3
    assert form.register is TutorRegister.PROFESSIONAL
    assert form.mode is TutorMode.GRAMMAR
    assert form.target_item == "そう"
    assert form.max_tokens == 750


@pytest.mark.parametrize(
    "overrides, field",
    [
        ({"messages": []}, "messages"),
        ({"messages": "reply"}, "messages"),
        ({"messages": [None]}, "messages"),
        ({"messages": [{"role": "system", "content": "Hi"}, REPLY]}, "messages"),
        ({"messages": [{"role": "user", "content": "Hi"}]}, "assistant"),
        ({"messages": [{"role": "assistant", "content": " "}]}, "content"),
        ({"jlpt_level": "N6"}, "jlpt_level"),
        ({"register": "unknown"}, "register"),
        ({"mode": "unknown"}, "mode"),
        ({"target_item": 12}, "target_item"),
        ({"max_tokens": True}, "max_tokens"),
        ({"max_tokens": 0}, "max_tokens"),
    ],
)
def test_lesson_rejects_invalid_input(overrides, field):
    with pytest.raises(ValueError, match=field):
        TutorLessonForm({"messages": [REPLY], **overrides})
