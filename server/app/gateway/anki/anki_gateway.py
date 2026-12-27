from typing import Any

import requests

from app.module.gateway_module import anki_server_url
from app.module.logging_module import logger
from app.util.exceptions import ServiceError

ANKI_VERSION = 6


class AnkiConnectError(ServiceError):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(f"AnkiConnect error: {detail}")


def post(action: str, params: dict | None = None) -> Any:
    """
    Send a request to the Anki server.
    :param action: The action to perform (e.g., "addNote").
    :param params: Additional parameters for the action.
    :return: The response from the Anki server.
    """
    payload = _anki_payload(action, params)
    logger.info("Sending %s request to Anki", action)
    try:
        response = requests.post(anki_server_url, json=payload)
        if response.status_code != 200:
            raise ServiceError(
                f"Anki server error: {response.status_code} - {response.text}"
            )
        body = response.json()
    except requests.RequestException as e:
        logger.error(f"Anki server request failed: {e}")
        raise ServiceError("Could not confirm the result from AnkiConnect") from e
    if not isinstance(body, dict) or not {"result", "error"} <= body.keys():
        raise ServiceError("Invalid response from AnkiConnect")
    if body["error"] is not None:
        if body["result"] is not None:
            raise ServiceError("Inconsistent result and error from AnkiConnect")
        raise AnkiConnectError(str(body["error"]))
    return body["result"]


def _anki_payload(action: str, params: dict | None = None) -> dict:
    """
    Create a payload for Anki API requests.
    :param action: The action to perform (e.g., "addNote").
    :param params: Additional parameters for the action.
    :return: A dictionary representing the payload.
    """
    payload = {
        "action": action,
        "version": ANKI_VERSION,
    }
    if params:
        payload["params"] = params
    return payload
