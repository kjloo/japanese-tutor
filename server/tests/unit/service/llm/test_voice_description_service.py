import json
from unittest.mock import patch

import pytest

from app.service.llm import voice_description_service
from app.util.exceptions import ServiceError


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_requests_original_english_delivery_in_both_turns(
    mock_generate,
):
    mock_generate.return_value = "  A warm, grounded voice with a gentle pause.  "
    text = "大丈夫。ここで待ってるよ。"

    description = voice_description_service.describe_voice(text)

    assert description == "A warm, grounded voice with a gentle pause."
    mock_generate.assert_called_once()
    call = mock_generate.call_args.kwargs
    assert "English only" in call["system_prompt"]
    assert "Invent a distinct voice for this line" in call["system_prompt"]
    assert "wording and punctuation" in call["system_prompt"]
    assert "Do not quote or translate" in call["system_prompt"]
    assert "no labels" in call["system_prompt"]
    assert "25–45 words" in call["system_prompt"]
    assert "gender and age" in call["system_prompt"]
    assert "pitch accent" in call["system_prompt"]
    assert "never reuse their wording" in call["system_prompt"]
    for example in (
        "A middle-aged man, around 40, with a mid-low pitch",
        "Deep beneath the ocean floor",
        "A grizzled male detective in his 50s",
        "Rain always washes away the footprints.",
        "A young woman in her mid-twenties",
        "Ready to get started?",
    ):
        assert example in call["system_prompt"]
    assert "→" not in call["system_prompt"]
    assert 'Spoken language: "Japanese"' in call["prompt"]
    assert text in call["prompt"]
    assert "Make up an original voice and delivery for this line." in call["prompt"]
    assert call["prompt"].endswith("Return only the voice description in English.")


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_keeps_at_most_two_sentences(mock_generate):
    expected = (
        "A woman in her thirties with a mid-low pitch and a bright, clear timbre. "
        "She enunciates crisply at an easy pace, sounding curious and warmly amused."
    )
    mock_generate.return_value = f"{expected} Do not use any theatrical pauses."

    assert voice_description_service.describe_voice("That was unexpected.") == expected
    mock_generate.assert_called_once()


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_retries_a_copied_reference_sentence(mock_generate):
    copied = "A middle-aged man, around 40, with a mid-low pitch and a warm, slightly resonant timbre."
    original = (
        "A teenage girl with a higher pitch and a thin, wavering timbre. "
        "She speaks slowly with uneven spacing, ending in an anxious whisper."
    )
    mock_generate.side_effect = [
        f'"{copied} He sounds frightened and walks slowly."',
        original,
    ]

    assert voice_description_service.describe_voice("怖いよ。") == original
    assert mock_generate.call_count == 2
    assert "copied a reference sentence" in mock_generate.call_args.kwargs["prompt"]


@pytest.mark.parametrize("repeat_long_reply", [False, True])
@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_retries_overlong_prose(mock_generate, repeat_long_reply):
    long_reply = "A bright voice with a very " + "very " * 46 + "high pitch."
    short_reply = "A young man's bright, high voice moves quickly with amused energy."
    mock_generate.side_effect = [
        long_reply,
        long_reply if repeat_long_reply else short_reply,
    ]

    if repeat_long_reply:
        with pytest.raises(ServiceError, match="too long"):
            voice_description_service.describe_voice("Say it again.")
    else:
        assert voice_description_service.describe_voice("Say it again.") == short_reply

    assert mock_generate.call_count == 2
    assert json.dumps(long_reply) in mock_generate.call_args.kwargs["prompt"]


@pytest.mark.parametrize(
    "first_reply",
    [
        "低沉而紧张的声音。",
        "A soft voice (こわい).",
        "A breathy 목소리.",
        "A voice with ｶﾅ.",
        "Use a soft voice.\nThen say “声音”.",
        "Use a low voice. Pause briefly. 然后提高音量。",
    ],
)
@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_retries_cjk_output_once(mock_generate, first_reply, caplog):
    text = "足音が近づいてくる……怖いよ。"
    mock_generate.side_effect = [first_reply, "A soft voice that’s barely audible."]

    with caplog.at_level("DEBUG", logger=voice_description_service._logger.name):
        description = voice_description_service.describe_voice(text)

    assert description == "A soft voice that’s barely audible."
    assert mock_generate.call_count == 2
    first_call, retry_call = (call.kwargs for call in mock_generate.call_args_list)
    assert retry_call["system_prompt"] == first_call["system_prompt"]
    assert text in retry_call["prompt"]
    assert "The previous reply contained CJK characters" in retry_call["prompt"]
    assert json.dumps(first_reply, ensure_ascii=False) in retry_call["prompt"]
    assert repr(first_reply) in caplog.text
    assert retry_call["prompt"].endswith(
        "Return only the voice description in English."
    )


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_raises_when_retry_still_contains_cjk(mock_generate, caplog):
    replies = ["A warm 声音.", "A gentle 声."]
    mock_generate.side_effect = replies

    with (
        caplog.at_level("DEBUG", logger=voice_description_service._logger.name),
        pytest.raises(ServiceError, match="CJK characters"),
    ):
        voice_description_service.describe_voice("大丈夫。ここで待ってるよ。")

    assert mock_generate.call_count == 2
    assert all(repr(reply) in caplog.text for reply in replies)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (
            "Voice description: A tight whisper。 Pause, then let the pitch drop！ 「怖いよ。」",
            "A tight whisper. Pause, then let the pitch drop!",
        ),
        (
            "**Pitch:** Start low and wavering\n**Texture:** Keep the voice breathy。",
            "Start low and wavering. Keep the voice breathy.",
        ),
        (
            "Pitch： Start low. Texture: Keep the voice breathy.",
            "Start low. Keep the voice breathy.",
        ),
        (
            "Pitch: Start low; Texture: Keep the voice breathy.",
            "Start low. Keep the voice breathy.",
        ),
        (
            "A low whisper: “足音が近づいてくる……”",
            "A low whisper.",
        ),
        (
            "A frightened whisper、『怖いよ。』 then a sharp inhale。",
            "A frightened whisper, then a sharp inhale.",
        ),
        (
            'Voice: Speak softly. Pause after "近づいてくる", then whisper "怖いよ。".',
            "Speak softly. Pause after that part of the line, then whisper that part of the line.",
        ),
    ],
)
@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_cleans_echoes_punctuation_and_fields(
    mock_generate, reply, expected
):
    mock_generate.return_value = reply

    assert (
        voice_description_service.describe_voice("足音が近づいてくる……怖いよ。")
        == expected
    )
    mock_generate.assert_called_once()


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_voice_description_retries_when_reply_is_only_a_quoted_echo(mock_generate):
    text = "足音が近づいてくる……怖いよ。"
    first_reply = f"「{text}」"
    mock_generate.side_effect = [first_reply, "Use a hushed, unsteady voice."]

    assert (
        voice_description_service.describe_voice(text)
        == "Use a hushed, unsteady voice."
    )
    assert mock_generate.call_count == 2
    assert (
        json.dumps(first_reply, ensure_ascii=False)
        in mock_generate.call_args.kwargs["prompt"]
    )
