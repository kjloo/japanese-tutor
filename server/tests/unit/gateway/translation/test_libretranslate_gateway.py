from unittest.mock import Mock

import httpx
import pytest

from app.gateway.translation.libretranslate_gateway import LibreTranslateGateway
from app.util.exceptions import ServiceError


@pytest.mark.parametrize("key", ["", "local-key"])
def test_libretranslate_uses_only_configured_url(monkeypatch, key):
    post = Mock(
        return_value=httpx.Response(
            200,
            json={"translatedText": "The cat sleeps."},
            request=httpx.Request("POST", "http://localhost:5000/translate"),
        )
    )
    monkeypatch.setattr(httpx, "post", post)

    assert (
        LibreTranslateGateway("http://localhost:5000/", key).translate("猫が寝る。")
        == "The cat sleeps."
    )

    assert post.call_args.args == ("http://localhost:5000/translate",)
    assert post.call_args.kwargs["json"] == {
        "q": "猫が寝る。",
        "source": "ja",
        "target": "en",
        "format": "text",
        **({"api_key": key} if key else {}),
    }
    assert not post.call_args.kwargs["follow_redirects"]


def test_libretranslate_maps_connection_failures(monkeypatch):
    monkeypatch.setattr(httpx, "post", Mock(side_effect=httpx.ConnectError("offline")))

    with pytest.raises(ServiceError, match="Translation unavailable"):
        LibreTranslateGateway("http://localhost:5000").translate("猫が寝る。")
