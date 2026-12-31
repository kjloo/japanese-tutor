import httpx

from app.gateway.translation.translation_gateway import TranslationGateway
from app.util.exceptions import ServiceError


class LibreTranslateGateway(TranslationGateway):
    def __init__(self, url: str, api_key: str = ""):
        self._url = f"{url.rstrip('/')}/translate"
        self._api_key = api_key

    def translate(
        self, text: str, *, source_lang: str = "JA", target_lang: str = "EN"
    ) -> str:
        payload = {
            "q": text,
            "source": source_lang.lower(),
            "target": target_lang.lower(),
            "format": "text",
        }
        if self._api_key:
            payload["api_key"] = self._api_key
        try:
            response = httpx.post(
                self._url, json=payload, timeout=10, follow_redirects=False
            )
            response.raise_for_status()
            return response.json()["translatedText"]
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError):
            raise ServiceError("Translation unavailable") from None
