import httpx
import pytest

from app.module import gateway_module
from app.module.config.translation_config import TranslationConfig
from app.service.speech import tts_service
from app.util.exceptions import ServiceError
from tests.fakes.fake_translation_gateway import FakeTranslationGateway
from tests.fakes.fake_tts_gateway import FakeTTSGateway


def test_translate_sentence(client, monkeypatch):
    gateway = FakeTranslationGateway(" The cat sleeps. ")
    monkeypatch.setattr(gateway_module, "translation_gateway", gateway)

    response = client.post("/api/speech/translate", json={"text": "猫が寝る。"})

    assert response.status_code == 200
    assert response.json() == {"translation": "The cat sleeps."}
    assert gateway.requests == [("猫が寝る。", "JA", "EN")]
    assert (
        client.post("/api/llm/translate", json={"text": "猫が寝る。"}).status_code
        == 404
    )


@pytest.mark.parametrize("payload", [{}, {"text": 7}, {"text": " \t　"}])
def test_translate_requires_nonblank_text(client, payload):
    assert client.post("/api/speech/translate", json=payload).status_code == 400


@pytest.mark.parametrize(
    "gateway",
    [FakeTranslationGateway(), FakeTranslationGateway(error=ServiceError("Offline"))],
)
def test_translate_returns_error_without_a_translation(client, monkeypatch, gateway):
    monkeypatch.setattr(gateway_module, "translation_gateway", gateway)

    response = client.post("/api/speech/translate", json={"text": "猫が寝る。"})

    assert response.status_code == 503
    assert response.json() == {"error": "Translation unavailable"}


def test_default_translation_sends_no_text_and_keeps_dictionary_and_audio_available(
    client, monkeypatch, tmp_path
):
    monkeypatch.delenv("TRANSLATION_PROVIDER", raising=False)
    monkeypatch.setattr(
        gateway_module,
        "translation_gateway",
        gateway_module.create_translation_gateway(TranslationConfig()),
    )
    monkeypatch.setattr(gateway_module, "tts_gateway", FakeTTSGateway(b"mp3"))
    monkeypatch.setattr(tts_service, "OUTPUT_DIR", tmp_path)

    def unexpected_network(*args, **kwargs):
        pytest.fail("Translation or definition attempted an external HTTP call")

    monkeypatch.setattr(httpx, "post", unexpected_network)
    response = client.post("/api/speech/translate", json={"text": "猫が寝る。"})
    assert response.status_code == 503
    definition = client.get("/api/speech/definition", params={"word": "猫"})
    assert definition.status_code == 200
    assert "cat" in definition.json()["definition"]
    clip = client.post(
        "/api/speech/generate",
        json={
            "text": "猫が寝る。",
            "lang": "Japanese",
            "mode": "generate",
            "instruct": "A calm speaker.",
            "filename": "猫",
        },
    )
    assert clip.status_code == 200
    assert clip.json()["filename"] == "Design_猫_01.mp3"
    assert (tmp_path / clip.json()["filename"]).read_bytes() == b"mp3"
