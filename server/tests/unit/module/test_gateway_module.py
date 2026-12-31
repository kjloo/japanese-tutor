from unittest.mock import Mock

import httpx
import pytest

from app.module.config.translation_config import TranslationConfig
from app.module.gateway_module import create_translation_gateway
from app.util.exceptions import ServiceError


@pytest.mark.parametrize(
    ("provider", "settings"),
    [
        (
            "none",
            {
                "AZURE_TRANSLATOR_KEY": "unused",
                "LIBRETRANSLATE_URL": "http://localhost:5000",
            },
        ),
        ("azure", {"LIBRETRANSLATE_URL": "http://localhost:5000"}),
        ("libretranslate", {"AZURE_TRANSLATOR_KEY": "unused"}),
    ],
)
def test_translation_never_falls_back(monkeypatch, provider, settings):
    for name in ("AZURE_TRANSLATOR_KEY", "LIBRETRANSLATE_URL"):
        monkeypatch.delenv(name, raising=False)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("TRANSLATION_PROVIDER", provider)
    post = Mock()
    monkeypatch.setattr(httpx, "post", post)

    with pytest.raises(ServiceError, match="Translation is not configured"):
        create_translation_gateway(TranslationConfig()).translate("猫が寝る。")

    post.assert_not_called()
