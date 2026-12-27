import pytest

from app.module.config.stt_config import STTConfig, STTProviderType

ENV_KEYS = ("STT_PROVIDER", "STT_MODEL", "STT_DEVICE", "STT_COMPUTE_TYPE")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_defaults_to_disabled():
    config = STTConfig({})

    assert config.provider is STTProviderType.NONE
    assert not config.enabled


def test_faster_whisper_defaults():
    config = STTConfig({"stt": {"provider": "faster-whisper"}})

    assert config.enabled
    assert (config.model, config.device, config.compute_type) == (
        "small",
        "auto",
        "int8",
    )


def test_environment_overrides_yaml(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", " Faster-Whisper ")
    monkeypatch.setenv("STT_MODEL", "large-v3-turbo")
    monkeypatch.setenv("STT_DEVICE", "cpu")
    monkeypatch.setenv("STT_COMPUTE_TYPE", "float32")

    config = STTConfig({"stt": {"provider": "none", "model": "tiny"}})

    assert config.provider is STTProviderType.FASTER_WHISPER
    assert (config.model, config.device, config.compute_type) == (
        "large-v3-turbo",
        "cpu",
        "float32",
    )


def test_rejects_unknown_provider(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "cloud")

    with pytest.raises(ValueError, match="STT_PROVIDER must be one of"):
        STTConfig({})


def test_rejects_blank_model(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "faster-whisper")
    monkeypatch.setenv("STT_MODEL", " ")

    with pytest.raises(ValueError, match="STT_MODEL"):
        STTConfig({}).validate()
