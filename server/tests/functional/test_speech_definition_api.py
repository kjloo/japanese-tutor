import pytest


def test_speech_definition_looks_up_local_dictionary(client):
    response = client.get("/api/speech/definition", params={"word": " 猫 "})

    assert response.status_code == 200
    assert "cat" in response.json()["definition"]
    assert any("cat" in sense for sense in response.json()["definitions"])


def test_shipped_dictionary_preserves_the_ordered_senses_of_heni(client):
    response = client.get("/api/speech/definition", params={"word": "変異"})

    assert response.status_code == 200
    assert response.json()["definitions"] == [
        "unusual occurrence",
        "variation",
        "mutation",
    ]


@pytest.mark.parametrize("word", [" ", "no such dictionary word"])
def test_speech_definition_returns_null_without_a_match(client, word):
    response = client.get("/api/speech/definition", params={"word": word})

    assert response.status_code == 200
    assert response.json() == {"definition": None, "definitions": []}


def test_speech_definition_requires_word(client):
    assert client.get("/api/speech/definition").status_code == 422
