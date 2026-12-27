from unittest.mock import Mock

import pytest

from app.gateway.anki import anki_gateway
from app.util.exceptions import ServiceError


def test_anki_error_in_successful_http_response(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {"result": None, "error": "note is a duplicate"}
    monkeypatch.setattr(anki_gateway.requests, "post", Mock(return_value=response))

    with pytest.raises(ServiceError, match="AnkiConnect error: note is a duplicate"):
        anki_gateway.post("addNote")


def test_null_result_without_anki_error_is_success(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {"result": None, "error": None}
    monkeypatch.setattr(anki_gateway.requests, "post", Mock(return_value=response))

    assert anki_gateway.post("guiEditNote", {"note": 123}) is None
