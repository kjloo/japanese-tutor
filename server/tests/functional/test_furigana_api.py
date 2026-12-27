import pytest


def test_copy_furigana(client):
    response = client.post("/api/speech/furigana", json={"text": " 高く\t跳ぶ。　"})

    assert response.status_code == 200
    assert response.json() == {"text": "高[たか]く 跳[と]ぶ。"}


@pytest.mark.parametrize("payload", [{}, {"text": 7}, {"text": " \t\n　"}])
def test_copy_furigana_requires_nonblank_text(client, payload):
    response = client.post("/api/speech/furigana", json=payload)

    assert response.status_code == 400
    assert response.json() == {"error": "Text must be a non-blank string"}
