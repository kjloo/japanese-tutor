import pytest


@pytest.mark.parametrize(
    ("text", "words"),
    [("猫と犬が走った。猫も走る。", ["猫", "犬", "走る"]), ("", []), (" \t　", [])],
)
def test_sentence_words(client, text, words):
    response = client.post("/api/speech/words", json={"text": text})

    assert response.status_code == 200
    assert response.json() == {"words": words}


@pytest.mark.parametrize("payload", [{}, {"text": 7}])
def test_sentence_words_requires_a_string(client, payload):
    response = client.post("/api/speech/words", json=payload)

    assert response.status_code == 400
