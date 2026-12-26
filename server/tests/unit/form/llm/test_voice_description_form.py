import pytest

from app.form.llm.voice_description_form import VoiceDescriptionForm


@pytest.mark.parametrize(
    ("payload", "language"),
    [
        ({"text": " こんにちは "}, None),
        ({"text": " こんにちは ", "language": " English "}, "English"),
    ],
)
def test_voice_description_form_trims_input(payload, language):
    form = VoiceDescriptionForm(payload)

    assert form.text == "こんにちは"
    assert form.language == language


@pytest.mark.parametrize("language", [" ", None, 123])
def test_voice_description_form_rejects_invalid_language(language):
    with pytest.raises(ValueError, match="Language must be a non-empty string"):
        VoiceDescriptionForm({"text": "こんにちは", "language": language})
