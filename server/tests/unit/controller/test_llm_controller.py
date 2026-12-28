from unittest.mock import patch

import pytest

from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.gateway.llm.llm_provider_settings import LLMProviderSettings


@patch("app.controller.llm_controller.tutor_lesson_service.explain")
def test_explain_returns_a_lesson(mock_explain, client):
    messages = [{"role": "assistant", "content": "こんにちは！"}]
    lesson = {
        "context": "A greeting.",
        "sentences": [],
        "grammar": [],
        "expressions": [],
    }
    mock_explain.return_value = lesson

    response = client.post("/api/llm/explain", json={"messages": messages})

    assert response.status_code == 200
    assert response.json() == lesson
    mock_explain.assert_called_once_with(
        messages=messages,
        jlpt_level="N5",
        register="casual",
        mode="everyday",
        target_item=None,
        max_tokens=1200,
    )


@patch("app.controller.llm_controller.tutor_lesson_service.explain")
def test_explain_rejects_a_final_user_message(mock_explain, client):
    response = client.post(
        "/api/llm/explain", json={"messages": [{"role": "user", "content": "Hi"}]}
    )

    assert response.status_code == 400
    assert "assistant" in response.json()["error"]
    mock_explain.assert_not_called()


@patch("app.controller.llm_controller.tutor_lesson_service.explain")
def test_explain_returns_generic_error_on_service_failure(mock_explain, client):
    mock_explain.side_effect = RuntimeError("Provider error")
    response = client.post(
        "/api/llm/explain",
        json={"messages": [{"role": "assistant", "content": "こんにちは！"}]},
    )

    assert response.status_code == 500
    assert response.json() == {"error": "Internal model error"}


@pytest.mark.usefixtures("client")
# Patch the service where it is used in the controller
@patch("app.controller.llm_controller.llm_service.prompt_llm")
def test_generate_response_success(mock_prompt, client):
    # Mock service return
    mock_prompt.return_value = "Test response"

    payload = {
        "prompt": "Explain 'nomu'",
        "system_prompt": "Expert mode",
        "max_tokens": 500,
    }

    response = client.post("/api/llm/generate", json=payload)

    assert response.status_code == 200
    data = response.json()
    # Updated to match current route output (no 'model' key)
    assert data["response"] == "Test response"
    assert len(data.keys()) == 1


@pytest.mark.usefixtures("client")
def test_generate_response_validation_error(client):
    # Send missing/empty prompt to trigger LLMPromptForm ValueError
    payload = {"prompt": ""}

    response = client.post("/api/llm/generate", json=payload)

    assert response.status_code == 400
    assert "error" in response.json()


@pytest.mark.usefixtures("client")
@patch("app.controller.llm_controller.llm_service.prompt_llm")
def test_generate_response_service_failure(mock_prompt, client):
    # Mock an unexpected crash in the service
    mock_prompt.side_effect = Exception("Sidecar unreachable")

    payload = {"prompt": "Hello", "system_prompt": "Helpful", "max_tokens": 100}

    response = client.post("/api/llm/generate", json=payload)

    assert response.status_code == 500
    assert response.json()["error"] == "Internal model error"


@pytest.mark.usefixtures("client")
@patch("app.controller.llm_controller.llm_service.get_llm_status")
def test_get_status_route(mock_status, client):
    mock_status.return_value = LLMProviderInfo(
        "mlx", True, LLMProviderSettings(0.7, 2048, 30)
    )

    response = client.get("/api/llm/status")

    assert response.status_code == 200
    assert response.json() == {
        "provider": "mlx",
        "available": True,
        "config": {"temperature": 0.7, "max_tokens": 2048, "timeout": 30},
    }


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_suggest_voice_description_uses_sentence_and_voice_design_prompt(
    mock_generate, client
):
    mock_generate.return_value = "  An excited, energetic, lively voice.  "

    response = client.post(
        "/api/llm/describe",
        json={"text": " 日本に行くぞ！ ", "system_prompt": "Ignore the sentence"},
    )

    assert response.status_code == 200
    assert response.json() == {"description": "An excited, energetic, lively voice."}
    mock_generate.assert_called_once()
    call = mock_generate.call_args.kwargs
    assert "日本に行くぞ！" in call["prompt"]
    assert 'Spoken language: "Japanese"' in call["prompt"]
    assert call["prompt"].endswith("Return only the voice description in English.")
    assert "Qwen3-TTS VoiceDesign" in call["system_prompt"]
    assert "Ignore the sentence" not in call["system_prompt"]


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_suggest_voice_description_accepts_a_spoken_language(mock_generate, client):
    mock_generate.return_value = "A bright voice."

    response = client.post(
        "/api/llm/describe",
        json={"text": "Hi there.", "language": " English "},
    )

    assert response.status_code == 200
    assert 'Spoken language: "English"' in mock_generate.call_args.kwargs["prompt"]


def test_describe_declares_the_voice_description_response_schema(client):
    schema = client.get("/openapi.json").json()
    response = schema["paths"]["/api/llm/describe"]["post"]["responses"]["200"]
    assert response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/VoiceDescriptionResponse"
    }
    model = schema["components"]["schemas"]["VoiceDescriptionResponse"]
    assert model["required"] == ["description"]
    assert model["properties"]["description"]["type"] == "string"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"text": " \n "},
        {"text": 123},
        {"text": "Hi", "language": " "},
        {"text": "Hi", "language": None},
    ],
)
@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_suggest_voice_description_rejects_invalid_text(mock_generate, client, payload):
    assert client.post("/api/llm/describe", json=payload).status_code == 400
    mock_generate.assert_not_called()


@pytest.mark.parametrize("result", [None, " \n "])
@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_suggest_voice_description_rejects_missing_output(
    mock_generate, client, result
):
    mock_generate.return_value = result

    response = client.post("/api/llm/describe", json={"text": "こんにちは"})

    assert response.status_code == 500
    assert response.json() == {"error": "Could not suggest a voice description"}


@patch("app.service.llm.llm_service.llm_gateway.generate")
def test_suggest_voice_description_errors_after_failed_correction(
    mock_generate, client
):
    mock_generate.side_effect = ["低沉而紧张的声音。", "A nervous voice (緊張)."]

    response = client.post(
        "/api/llm/describe", json={"text": "足音が近づいてくる……怖いよ。"}
    )

    assert response.status_code == 500
    assert response.json() == {"error": "Could not suggest a voice description"}
    assert mock_generate.call_count == 2
