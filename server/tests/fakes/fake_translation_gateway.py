from app.gateway.translation.translation_gateway import TranslationGateway


class FakeTranslationGateway(TranslationGateway):
    def __init__(self, translation: str = "", error: Exception | None = None):
        self.translation = translation
        self.error = error
        self.requests: list[tuple[str, str, str]] = []

    def translate(
        self, text: str, *, source_lang: str = "JA", target_lang: str = "EN"
    ) -> str:
        self.requests.append((text, source_lang, target_lang))
        if self.error is not None:
            raise self.error
        return self.translation
