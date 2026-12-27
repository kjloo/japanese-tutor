import pytest


def test_speech_definition_looks_up_local_dictionary(client):
    response = client.get("/api/speech/definition", params={"word": " 猫 "})

    assert response.status_code == 200
    assert "cat" in response.json()["definition"]


@pytest.mark.parametrize("word", [" ", "no such dictionary word"])
def test_speech_definition_returns_null_without_a_match(client, word):
    response = client.get("/api/speech/definition", params={"word": word})

    assert response.status_code == 200
    assert response.json() == {"definition": None}
