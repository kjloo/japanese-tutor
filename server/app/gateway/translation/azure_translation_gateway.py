import httpx

from app.gateway.translation.translation_gateway import TranslationGateway
from app.util.exceptions import ServiceError


class AzureTranslationGateway(TranslationGateway):
    def __init__(self, key: str, region: str = ""):
        self._key = key
        self._region = region

    def translate(
        self, text: str, *, source_lang: str = "JA", target_lang: str = "EN"
    ) -> str:
        headers = {"Ocp-Apim-Subscription-Key": self._key}
        if self._region:
            headers["Ocp-Apim-Subscription-Region"] = self._region
        try:
            response = httpx.post(
                "https://api.cognitive.microsofttranslator.com/translate",
                params={
                    "api-version": "3.0",
                    "from": source_lang.lower(),
                    "to": target_lang.lower(),
                },
                headers=headers,
                json=[{"Text": text}],
                timeout=10,
                follow_redirects=False,
            )
            response.raise_for_status()
            return response.json()[0]["translations"][0]["text"]
        except (httpx.HTTPError, ValueError, IndexError, KeyError, TypeError):
            raise ServiceError("Translation unavailable") from None
