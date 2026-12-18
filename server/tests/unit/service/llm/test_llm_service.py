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
    ],
)
@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_retries_cjk_output_once(mock_generate, first_reply):
    text = "足音が近づいてくる……怖いよ。"
    mock_generate.side_effect = [first_reply, "A soft voice that’s barely audible."]

    description = llm_service.suggest_voice_description(text)

    assert description == "A soft voice that’s barely audible."
    assert mock_generate.call_count == 2
    first_call, retry_call = (call.kwargs for call in mock_generate.call_args_list)
    assert retry_call["system_prompt"] == first_call["system_prompt"]
    assert text in retry_call["prompt"]
    assert "The previous reply contained CJK characters" in retry_call["prompt"]
    assert first_reply not in retry_call["prompt"]
    assert retry_call["prompt"].endswith(
        "Return only the voice description in English."
    )


@patch.object(llm_service.llm_gateway, "generate")
def test_voice_description_raises_when_retry_still_contains_cjk(mock_generate):
    mock_generate.side_effect = ["A warm 声音.", "A gentle 声."]

    with pytest.raises(ServiceError, match="CJK characters"):
        llm_service.suggest_voice_description("大丈夫。ここで待ってるよ。")

    assert mock_generate.call_count == 2
