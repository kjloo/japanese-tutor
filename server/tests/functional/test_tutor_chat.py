from app.gateway.llm import llm_gateway


def test_chat_round_trip(client, monkeypatch):
    def respond(messages, max_tokens):
        assert messages[0]["role"] == "system"
        assert "JLPT N4" in messages[0]["content"]
        assert "あなたの名前は「さくら」" in messages[0]["content"]
        assert messages[1:] == history
        assert max_tokens == 1000
        return "もちろんです。"

    history = [
        {"role": "user", "content": "職場で練習したいです"},
        {"role": "assistant", "content": "会議の準備をしましょう"},
        {"role": "user", "content": "資料を見てもいいですか？"},
    ]
    monkeypatch.setattr(llm_gateway, "chat", respond)

    response = client.post(
        "/api/llm/chat",
        json={
            "jlpt_level": "N4",
            "register": "professional",
            "messages": history,
            "partner_name": "さくら",
        },
    )
    assert response.status_code == 200
    assert response.json() == {"response": "もちろんです。"}


def test_chat_invalid_messages(client):
    response = client.post("/api/llm/chat", json={"messages": []})

    assert response.status_code == 400
    assert "messages" in response.json()["error"]


def test_chat_provider_unavailable(client, monkeypatch):
    monkeypatch.setattr(llm_gateway, "llm_provider", None)

    response = client.post(
        "/api/llm/chat", json={"messages": [{"role": "user", "content": "こんにちは"}]}
    )
    assert response.status_code == 500
    assert response.json() == {"error": "Internal model error"}


def test_chat_returns_usable_answer_even_when_practice_target_is_missing(
    client, monkeypatch
):
    answer = "八時なら行けます。"
    monkeypatch.setattr(llm_gateway, "chat", lambda *args, **kwargs: answer)

    response = client.post(
        "/api/llm/chat",
        json={
            "mode": "vocabulary",
            "target_item": "忘れ物",
            "messages": [{"role": "user", "content": "何時なら来られる？"}],
        },
    )
    assert response.status_code == 200
    assert response.json() == {"response": answer}


def test_chat_quality_exhaustion_returns_error_without_rejected_text(
    client, monkeypatch
):
    monkeypatch.setattr(llm_gateway, "chat", lambda *args, **kwargs: "OnePlusだよ。")

    response = client.post(
        "/api/llm/chat", json={"messages": [{"role": "user", "content": "こんにちは"}]}
    )

    assert response.status_code == 500
    assert response.json() == {"error": "Internal model error"}
