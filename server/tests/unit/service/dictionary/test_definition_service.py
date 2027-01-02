from unittest.mock import Mock

import pytest

from app.model.short_def import ShortDef
from app.service.dictionary.definition_service import DefinitionService
from app.util.exceptions import ServiceError
from tests.fakes.fake_dictionary_gateway import FakeDictionaryGateway


def test_lookup_definition_normalizes_and_only_reads_senses(monkeypatch):
    gateway = FakeDictionaryGateway()
    gateway.senses["カナ"] = ["kana", "syllabary"]
    senses = Mock(wraps=gateway.lookup_senses)
    monkeypatch.setattr(gateway, "lookup_senses", senses)
    short = Mock()
    monkeypatch.setattr(gateway, "lookup_short", short)

    assert DefinitionService(gateway).lookup_definition("　ｶﾅ ") == (
        "(1): kana\n(2): syllabary",
        ["kana", "syllabary"],
    )
    senses.assert_called_once_with("カナ")
    short.assert_not_called()


def test_lookup_definition_distinguishes_blank_unknown_and_senseless(monkeypatch):
    gateway = FakeDictionaryGateway()
    gateway.senses["語"] = []
    senses = Mock(wraps=gateway.lookup_senses)
    monkeypatch.setattr(gateway, "lookup_senses", senses)
    service = DefinitionService(gateway)

    assert service.lookup_definition("　 ") == (None, [])
    senses.assert_not_called()
    assert service.lookup_definition("missing") == (None, [])
    assert service.lookup_definition("語") == ("", [])


def test_lookup_with_fallback_uses_matching_forms_parts_of_speech():
    gateway = FakeDictionaryGateway()
    lemma_entry = ShortDef("to eat", "食べる", "たべる", "taberu")
    exact_entry = ShortDef("ate", "食べた", "たべた", "tabeta")
    gateway.short_entries["食べる"] = lemma_entry
    gateway.parts_of_speech["食べる"] = ["Verb"]
    service = DefinitionService(gateway)

    assert service.lookup_with_fallback(" 食べた ", " 食べる ") == (
        lemma_entry,
        ["Verb"],
    )
    gateway.short_entries["食べた"] = exact_entry
    gateway.parts_of_speech["食べた"] = ["Expression"]
    assert service.lookup_with_fallback("食べた", "食べる") == (
        exact_entry,
        ["Expression"],
    )
    assert service.lookup_with_fallback("missing", "also missing") == (None, [])


def test_lookup_short_keeps_alternatives_and_lookup_priority_normalizes():
    gateway = FakeDictionaryGateway()
    entry = ShortDef(
        "books", "図書", "としょ", "tosho", alternative_readings=("a", "b")
    )
    gateway.short_entries["図書"] = entry
    gateway.priorities["カナ"] = 600
    service = DefinitionService(gateway)

    assert service.lookup_short("　図書　") is entry
    assert service.lookup_short("") is None
    assert service.lookup_priority(" ｶﾅ　") == 600
    assert service.lookup_priority("") == 0
    assert service.lookup_priority("missing") == 0


def test_lookup_definition_does_not_treat_gateway_error_as_no_match(monkeypatch):
    gateway = FakeDictionaryGateway()
    monkeypatch.setattr(
        gateway, "lookup_senses", Mock(side_effect=ServiceError("dictionary failed"))
    )

    with pytest.raises(ServiceError, match="dictionary failed"):
        DefinitionService(gateway).lookup_definition("語")
