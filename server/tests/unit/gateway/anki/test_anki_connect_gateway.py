import logging
from unittest.mock import Mock

import pytest
import requests

from app.gateway.anki.anki_connect_gateway import AnkiConnectGateway
from app.gateway.anki.anki_duplicate_note_error import AnkiDuplicateNoteError
from app.gateway.anki.anki_model import AnkiModel
from app.gateway.anki.anki_note import AnkiNote
from app.gateway.anki.anki_note_draft import AnkiNoteDraft
from app.gateway.anki.anki_note_preflight import AnkiNotePreflight
from app.util.exceptions import ServiceError

URL = "http://anki.test"
DRAFT = AnkiNoteDraft("Japanese", "Custom", {"Front": "猫"}, ["mine"])


@pytest.fixture
def post(monkeypatch):
    post = Mock()
    monkeypatch.setattr(requests, "post", post)
    return post


def rpc(post, result=None, error=None):
    post.return_value = Mock(
        status_code=200,
        json=Mock(
            return_value={
                "result": result,
                "error": error,
            }
        ),
    )


def test_anki_error_in_successful_http_response(post):
    rpc(post, error="note is a duplicate")
    with pytest.raises(ServiceError, match="AnkiConnect error: note is a duplicate"):
        AnkiConnectGateway(URL).add_note(DRAFT)


def test_null_result_without_anki_error_is_success(post):
    rpc(post)
    assert AnkiConnectGateway(URL).open_note_in_gui(123) is None
    post.assert_called_once_with(
        URL,
        json={
            "action": "guiEditNote",
            "version": 6,
            "params": {"note": 123},
        },
    )


@pytest.mark.parametrize("body", [None, {}, {"result": 1, "error": "error"}])
def test_malformed_rpc_result(post, body):
    post.return_value = Mock(status_code=200, json=Mock(return_value=body))
    with pytest.raises(ServiceError, match="AnkiConnect"):
        AnkiConnectGateway(URL).get_decks()


def test_transport_errors_do_not_confirm_duplicates(post):
    gateway = AnkiConnectGateway(URL)
    post.side_effect = requests.Timeout("duplicate")
    with pytest.raises(ServiceError, match="Could not confirm") as exc:
        gateway.add_note(DRAFT)
    assert not isinstance(exc.value, AnkiDuplicateNoteError)
    post.side_effect = None
    post.return_value = Mock(status_code=503, text="Unavailable")
    with pytest.raises(ServiceError, match="503 - Unavailable"):
        gateway.get_decks()
    post.return_value = Mock(status_code=200)
    post.return_value.json.side_effect = requests.exceptions.JSONDecodeError(
        "bad", "", 0
    )
    with pytest.raises(ServiceError, match="Could not confirm"):
        gateway.get_decks()


def test_transport_errors_include_endpoint_and_underlying_reason(post):
    post.side_effect = requests.ConnectionError("name resolution failed")

    with pytest.raises(ServiceError) as exc:
        AnkiConnectGateway(URL).get_decks()

    message = str(exc.value)
    assert "Could not confirm the result from AnkiConnect" in message
    assert URL in message
    assert "name resolution failed" in message


def test_transport_errors_redact_url_credentials(post, caplog):
    raw_url = "http://user:secret@anki.test:8765/anki?access_token=query"
    normalized_url = raw_url.replace("user", "%75ser").replace("secret", "s%65cret")
    post.side_effect = requests.ConnectionError(
        f"connection to {normalized_url} failed"
    )
    caplog.set_level(logging.ERROR)

    with pytest.raises(ServiceError) as exc:
        AnkiConnectGateway(raw_url).get_decks()

    exposed = str(exc.value) + caplog.text
    assert "http://anki.test:8765/anki" in exposed
    assert "connection to http://anki.test:8765/anki failed" in exposed
    for sensitive in ("user", "secret", "access_token=query"):
        assert sensitive not in exposed


def test_transport_errors_redact_trimmed_urls_with_quoted_credentials(post, caplog):
    raw_url = "  http://us'er:secret@anki.test:invalid/anki?access_token=query"
    trimmed_url = raw_url.strip()
    post.side_effect = requests.ConnectionError(
        f"Invalid URL '{trimmed_url}': invalid port"
    )
    caplog.set_level(logging.ERROR)

    with pytest.raises(ServiceError) as exc:
        AnkiConnectGateway(raw_url).get_decks()

    exposed = str(exc.value) + caplog.text
    for sensitive in ("us'er", "secret", "access_token=query"):
        assert sensitive not in exposed


def test_recognizes_confirmed_duplicate(post):
    rpc(post, error="cannot create note because it is a duplicate")
    with pytest.raises(AnkiDuplicateNoteError) as exc:
        AnkiConnectGateway(URL).add_note(DRAFT)
    assert exc.value.confirmed


def test_notes_and_models_are_decoded_to_domain_records(post):
    gateway = AnkiConnectGateway(URL)
    rpc(
        post,
        [
            {},
            {
                "noteId": 123,
                "modelName": "Custom",
                "cards": [321],
                "fields": {"Front": {"value": "猫", "order": 0}},
            },
        ],
    )
    assert gateway.get_notes_info([123, 999]) == [
        AnkiNote(123, "Custom", {"Front": "猫"}, [321])
    ]
    rpc(post, [{"id": 2, "name": "Custom", "flds": []}])
    assert gateway.find_models_by_ids([2]) == [AnkiModel(2, "Custom")]


def test_draft_is_encoded_for_preflight_and_add(post):
    gateway = AnkiConnectGateway(URL)
    wire = {
        "deckName": "Japanese",
        "modelName": "Custom",
        "fields": {"Front": "猫"},
        "tags": ["mine"],
    }
    rpc(post, [{"canAdd": False, "error": "First field is empty"}])
    assert gateway.can_add_note(DRAFT) == AnkiNotePreflight(
        False, "First field is empty"
    )
    assert post.call_args.kwargs["json"]["params"] == {"notes": [wire]}
    rpc(post, 123)
    assert gateway.add_note(DRAFT) == 123
    assert post.call_args.kwargs["json"]["params"] == {"note": wire}


def test_malformed_note_details_raise_service_error(post):
    rpc(post, [{"noteId": 123, "fields": {"Front": "猫"}}])
    with pytest.raises(ServiceError, match="Invalid AnkiConnect note details"):
        AnkiConnectGateway(URL).get_notes_info([123])


def test_media_uses_bytes_and_never_requests_overwrite(post):
    rpc(post, "stored.mp3")
    assert AnkiConnectGateway(URL).store_media_file("new.mp3", b"audio") == "stored.mp3"
    post.assert_called_once_with(
        URL,
        json={
            "action": "storeMediaFile",
            "version": 6,
            "params": {
                "filename": "new.mp3",
                "data": "YXVkaW8=",
                "deleteExisting": False,
            },
        },
    )


def test_find_notes_escapes_literals_and_accepts_empty_results(post):
    rpc(post, [])
    assert AnkiConnectGateway(URL).find_notes('A"B', " cat ") == []
    post.assert_called_once_with(
        URL,
        json={
            "action": "findNotes",
            "version": 6,
            "params": {"query": '"deck:A\\"B" "cat"'},
        },
    )


@pytest.mark.parametrize(
    ("query", "search"),
    [
        ("  覆う ", r'("覆う" OR "re:(?:覆| ?覆\[[ぁ-ゖゝゞァ-ヺヽヾー]+\])う")'),
        (
            "覆える",
            r'("覆える" OR "re:(?:覆| ?覆\[[ぁ-ゖゝゞァ-ヺヽヾー]+\])える")',
        ),
        (
            '取り戻す+"',
            (
                r'("取り戻す+\"" OR "re:(?:取| ?取\[[ぁ-ゖゝゞァ-ヺヽヾー]+\])り'
                r'(?:戻| ?戻\[[ぁ-ゖゝゞァ-ヺヽヾー]+\])す\+\x{22}")'
            ),
        ),
        ("  ", ""),
    ],
)
def test_find_notes_searches_for_plain_and_furigana_text(post, query, search):
    rpc(post, [123])

    assert AnkiConnectGateway(URL).find_notes("日本語::単語", query) == [123]
    post.assert_called_once_with(
        URL,
        json={
            "action": "findNotes",
            "version": 6,
            "params": {"query": f'"deck:日本語::単語" {search}'.rstrip()},
        },
    )


def test_find_notes_rejects_invalid_results(post):
    rpc(post, {"123": "note ID"})

    with pytest.raises(ServiceError, match="Invalid AnkiConnect note search response"):
        AnkiConnectGateway(URL).find_notes("日本語", "覆う")
