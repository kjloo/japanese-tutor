from app.gateway.translation.translation_gateway import TranslationGateway
from app.util.exceptions import ServiceError


class DisabledTranslationGateway(TranslationGateway):
    def translate(
        self, text: str, *, source_lang: str = "JA", target_lang: str = "EN"
    ) -> str:
        raise ServiceError("Translation is not configured")
