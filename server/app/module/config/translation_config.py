import os
from enum import StrEnum


class TranslationProvider(StrEnum):
    NONE = "none"
    AZURE = "azure"
    LIBRETRANSLATE = "libretranslate"


class TranslationConfig:
    def __init__(self):
        provider = os.getenv("TRANSLATION_PROVIDER", "none").strip().lower() or "none"
        try:
            self.provider = TranslationProvider(provider)
        except ValueError:
            allowed = ", ".join(TranslationProvider)
            raise ValueError(
                f"TRANSLATION_PROVIDER must be one of: {allowed}"
            ) from None

        self.azure_key = os.getenv("AZURE_TRANSLATOR_KEY", "").strip()
        self.azure_region = os.getenv("AZURE_TRANSLATOR_REGION", "").strip()
        self.libretranslate_url = os.getenv("LIBRETRANSLATE_URL", "").strip()
        self.libretranslate_api_key = os.getenv("LIBRETRANSLATE_API_KEY", "").strip()
