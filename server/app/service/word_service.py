import json
from enum import Enum, auto
from pathlib import Path
from queue import Queue
from threading import Lock

from app.model.frequency.word_entry import WordEntry
from app.module import repository_module
from app.module.dictionary_module import ignore_list, ignore_list_file
from app.module.logging_module import logger
from app.module.socket_module import socketio
from app.service.anki import anki_service


class WordCheckCancelledError(Exception):
    pass


class _WordCheckSignal(Enum):
    CANCELLED = auto()


_pending_responses: dict[str, tuple[str, Queue[bool | _WordCheckSignal]]] = {}
_pending_lock = Lock()


def get_ignore_list() -> set[str]:
    return ignore_list


def update_from_anki(deck_id: int, field_name: str) -> list[str]:
    """
    Merge Anki words into the ignore list and persist the merged list.
    :param deck_id: The ID of the Anki deck.
    :param field_name: The name of the field to extract from Anki.
    :return: The stored ignore list.
    """
    anki_words = anki_service.get_cards_in_deck(deck_id, field_name)
    logger.debug(f"Words from Anki: {anki_words}")

    ignore_list.update(anki_words)
    return repository_module.word_repository.add_words(list(ignore_list))


def export_to_file() -> list[str]:
    """
    Export the ignore list to a file.
    """
    _write_to_file(list(ignore_list))
    logger.debug(f"Ignore list exported to {ignore_list_file}")
    return list(ignore_list)


@socketio.on("word_response")
def _handle_response(sid: str, response: dict) -> None:
    if not isinstance(response, dict) or not isinstance(response.get("answer"), bool):
        return

    with _pending_lock:
        pending = _pending_responses.get(sid)
        if pending is None or response.get("word") != pending[0]:
            return
        del _pending_responses[sid]
        pending[1].put_nowait(response["answer"])


@socketio.on("disconnect")
def _handle_disconnect(sid: str, _reason: str) -> None:
    with _pending_lock:
        pending = _pending_responses.pop(sid, None)
        if pending is not None:
            pending[1].put_nowait(_WordCheckSignal.CANCELLED)


def ask_user(entries: dict[str, WordEntry], sid: str) -> dict[str, WordEntry]:
    """
    Asks user if they already know the word and waits for their response.
    Removes words with a True response from the entries and adds them to the ignore list.
    """
    if not socketio.is_connected(sid):
        raise WordCheckCancelledError

    for word in list(entries):
        logger.debug(f"Requesting user input for word: {word}")
        response: Queue[bool | _WordCheckSignal] = Queue(maxsize=1)
        with _pending_lock:
            if not socketio.is_connected(sid):
                raise WordCheckCancelledError
            if sid in _pending_responses:
                raise RuntimeError("Word Check is already waiting for this socket.")
            _pending_responses[sid] = (word, response)

        try:
            socketio.emit("word_check", entries[word].to_word_check_dict(), to=sid)
            answer = response.get()
            if answer is _WordCheckSignal.CANCELLED:
                raise WordCheckCancelledError
            if answer is True:
                entries.pop(word, None)
                _update_ignore_list([word])
        finally:
            with _pending_lock:
                if _pending_responses.get(sid) == (word, response):
                    del _pending_responses[sid]

    return entries


def _update_ignore_list(word_list: list[str]) -> None:
    """
    Update the ignore list by adding a word to it.
    :param word_list: The list of words to be added to the ignore list.
    """
    ignore_list.update(word_list)
    repository_module.word_repository.add_words(word_list)


def _write_to_file(word_list: list[str]) -> None:
    """
    Write the ignore list to a file.
    :param word_list: The list of words to be added to the ignore list.
    """
    Path(ignore_list_file).parent.mkdir(parents=True, exist_ok=True)
    with open(ignore_list_file, "w", encoding="utf-8") as f:
        json.dump(word_list, f, ensure_ascii=False, indent=4)
