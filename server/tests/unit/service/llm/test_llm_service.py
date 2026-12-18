import json
from unittest.mock import patch

import pytest

from app.service.llm import llm_service
from app.util.exceptions import ServiceError


@patch("app.service.llm.llm_service.llm_gateway")
def test_prompt_llm_calls_gateway(mock_gateway):
    # Setup mock return value
    mock_gateway.generate.return_value = "こんにちは！"

    # Execute
    response = llm_service.prompt_llm(
        user_prompt="Hello", system_prompt="You are helpful", max_tokens=100
    )

    # Assertions
    assert response == "こんにちは！"
    mock_gateway.generate.assert_called_once_with(
        prompt="Hello", system_prompt="You are helpful", max_tokens=100
    )


@patch("app.service.llm.llm_service.llm_gateway")
def test_prompt_llm_raises_exception_on_none(mock_gateway):
    # Setup gateway to return None
    mock_gateway.generate.return_value = None

    # Execute and Assert
    with pytest.raises(Exception, match="LLM provider returned no response"):
        llm_service.prompt_llm("Hello", "System", 100)


@patch("app.service.llm.llm_service.llm_gateway")
def test_get_llm_status(mock_gateway):
    # Setup mock status data
    expected_status = {"loaded": True, "model_path": "/path/to/model"}
    mock_gateway.get_provider_info.return_value = expected_status

    status = llm_service.get_llm_status()

    assert status == expected_status
    mock_gateway.get_provider_info.assert_called_once()


@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_requests_original_english_delivery_in_both_turns(
    mock_generate,
):
    mock_generate.return_value = "  A warm, grounded voice with a gentle pause.  "
    text = "大丈夫。ここで待ってるよ。"

    description = llm_service.suggest_voice_description(text)

    assert description == "A warm, grounded voice with a gentle pause."
    mock_generate.assert_called_once()
    call = mock_generate.call_args.kwargs
    assert "English only" in call["system_prompt"]
    assert "Invent a distinct voice for this line" in call["system_prompt"]
    assert "wording and punctuation" in call["system_prompt"]
    assert "Do not quote or translate" in call["system_prompt"]
    assert "no labels" in call["system_prompt"]
    assert "→" not in call["system_prompt"]
    assert text in call["prompt"]
    assert "Make up an original voice and delivery for this line." in call["prompt"]
    assert call["prompt"].endswith("Return only the voice description in English.")


@pytest.mark.parametrize(
    "first_reply",
    [
        "低沉而紧张的声音。",
        "A soft voice (こわい).",
        "A breathy 목소리.",
        "A voice with ｶﾅ.",
        "Use a soft voice.\nThen say “声音”.",
    ],
)
@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_retries_cjk_output_once(mock_generate, first_reply, caplog):
    text = "足音が近づいてくる……怖いよ。"
    mock_generate.side_effect = [first_reply, "A soft voice that’s barely audible."]

    with caplog.at_level("DEBUG", logger=llm_service.logger.name):
        description = llm_service.suggest_voice_description(text)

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


@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_raises_when_retry_still_contains_cjk(mock_generate, caplog):
    replies = ["A warm 声音.", "A gentle 声."]
    mock_generate.side_effect = replies

    with (
        caplog.at_level("DEBUG", logger=llm_service.logger.name),
        pytest.raises(ServiceError, match="CJK characters"),
    ):
        llm_service.suggest_voice_description("大丈夫。ここで待ってるよ。")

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
@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_cleans_echoes_punctuation_and_fields(
    mock_generate, reply, expected
):
    mock_generate.return_value = reply

    assert (
        llm_service.suggest_voice_description("足音が近づいてくる……怖いよ。")
        == expected
    )
    mock_generate.assert_called_once()


@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_retries_when_reply_is_only_a_quoted_echo(mock_generate):
    text = "足音が近づいてくる……怖いよ。"
    first_reply = f"「{text}」"
    mock_generate.side_effect = [first_reply, "Use a hushed, unsteady voice."]

    assert (
        llm_service.suggest_voice_description(text) == "Use a hushed, unsteady voice."
    )
    assert mock_generate.call_count == 2
    assert (
        json.dumps(first_reply, ensure_ascii=False)
        in mock_generate.call_args.kwargs["prompt"]
    )
