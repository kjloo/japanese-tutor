from unittest.mock import Mock

import httpx
import pytest

from app.gateway.translation.azure_translation_gateway import AzureTranslationGateway
from app.util.exceptions import ServiceError


@pytest.mark.parametrize("region", ["", "eastus"])
def test_azure_uses_standard_v3_translation(monkeypatch, region):
    post = Mock(
        return_value=httpx.Response(
            200,
            json=[{"translations": [{"text": "The cat sleeps."}]}],
            request=httpx.Request(
                "POST", "https://api.cognitive.microsofttranslator.com/translate"
            ),
        )
    )
    monkeypatch.setattr(httpx, "post", post)

    assert (
        AzureTranslationGateway("test-key", region).translate("猫が寝る。")
        == "The cat sleeps."
    )

    (url,) = post.call_args.args
    args = post.call_args.kwargs
    assert url == "https://api.cognitive.microsofttranslator.com/translate"
    assert args["params"] == {"api-version": "3.0", "from": "ja", "to": "en"}
    assert args["headers"] == {
        "Ocp-Apim-Subscription-Key": "test-key",
        **({"Ocp-Apim-Subscription-Region": region} if region else {}),
    }
    assert args["json"] == [{"Text": "猫が寝る。"}]
    assert not args["follow_redirects"]


@pytest.mark.parametrize(("status", "payload"), [(302, {}), (429, {}), (200, [])])
def test_azure_maps_invalid_responses_to_service_error(monkeypatch, status, payload):
    response = httpx.Response(
        status, json=payload, request=httpx.Request("POST", "https://azure.test")
    )
    monkeypatch.setattr(httpx, "post", Mock(return_value=response))

    with pytest.raises(ServiceError, match="Translation unavailable"):
        AzureTranslationGateway("test-key").translate("猫が寝る。")
