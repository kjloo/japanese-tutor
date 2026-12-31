import pytest

from app.module.config.translation_config import TranslationConfig, TranslationProvider


def test_translation_defaults_to_none_even_when_credentials_exist(monkeypatch):
    monkeypatch.delenv("TRANSLATION_PROVIDER", raising=False)
    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "unused")
    monkeypatch.setenv("LIBRETRANSLATE_URL", "http://localhost:5000")
    assert TranslationConfig().provider is TranslationProvider.NONE


def test_translation_reads_explicit_settings(monkeypatch):
    for name, value in {
        "TRANSLATION_PROVIDER": " LibreTranslate ",
        "LIBRETRANSLATE_URL": " http://localhost:5000 ",
        "LIBRETRANSLATE_API_KEY": " local-key ",
        "AZURE_TRANSLATOR_KEY": " hosted-key ",
        "AZURE_TRANSLATOR_REGION": " eastus ",
    }.items():
        monkeypatch.setenv(name, value)

    config = TranslationConfig()
    assert config.provider is TranslationProvider.LIBRETRANSLATE
    assert config.libretranslate_url == "http://localhost:5000"
    assert config.libretranslate_api_key == "local-key"
    assert config.azure_key == "hosted-key"
    assert config.azure_region == "eastus"


@pytest.mark.parametrize("provider", ["deepl", "mymemory", "invalid"])
def test_unsupported_providers_are_rejected(monkeypatch, provider):
    monkeypatch.setenv("TRANSLATION_PROVIDER", provider)
    with pytest.raises(ValueError, match="TRANSLATION_PROVIDER"):
        TranslationConfig()
