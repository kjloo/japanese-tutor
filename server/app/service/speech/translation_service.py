from app.gateway.translation.translation_gateway import TranslationGateway
from app.module import gateway_module
from app.util.exceptions import ServiceError


class TranslationService:
    def __init__(self, gateway: TranslationGateway):
        self._gateway = gateway

    def translate(self, text: str) -> str:
        reply = self._gateway.translate(text, source_lang="JA", target_lang="EN")
        if not isinstance(reply, str) or not reply.strip():
            raise ServiceError("No translation returned")
        return reply.strip()


def translate(text: str) -> str:
    return TranslationService(gateway_module.translation_gateway).translate(text)
