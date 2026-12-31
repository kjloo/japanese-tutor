import pytest

from app.service.speech.translation_service import TranslationService
from app.util.exceptions import ServiceError
from tests.fakes.fake_translation_gateway import FakeTranslationGateway


def test_translate_uses_japanese_to_english_gateway():
    gateway = FakeTranslationGateway(" The cat sleeps.\n")

    assert TranslationService(gateway).translate("猫が寝る。") == "The cat sleeps."
    assert gateway.requests == [("猫が寝る。", "JA", "EN")]


@pytest.mark.parametrize("reply", [None, "", " \n"])
def test_translate_rejects_empty_provider_replies(reply):
    with pytest.raises(ServiceError, match="No translation"):
        TranslationService(FakeTranslationGateway(reply)).translate("猫が寝る。")
