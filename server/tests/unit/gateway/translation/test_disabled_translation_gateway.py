import pytest

from app.gateway.translation.disabled_translation_gateway import (
    DisabledTranslationGateway,
)
from app.util.exceptions import ServiceError


def test_disabled_translation_is_unavailable():
    with pytest.raises(ServiceError, match="Translation is not configured"):
        DisabledTranslationGateway().translate("猫が寝る。")
