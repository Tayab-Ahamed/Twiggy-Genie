def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_chat_stream_reports_tool_progress_before_reply(client, monkeypatch):
    import uuid
    import genie

    client.post("/api/auth/signup", json={"email": f"stream-{uuid.uuid4().hex}@example.test",
                                        "password": "stream-test-pass", "city": "Bengaluru"})

    async def fake_turn(db, user, message, conversation_id=None, on_event=None):
        await on_event({"tool": "search_restaurants", "state": "started"})
        await on_event({"tool": "search_restaurants", "state": "completed"})
        return {"conversation_id": "test-stream", "reply": "Here are the options.",
                "tool_trace": ["search_restaurants"]}

    monkeypatch.setattr(genie, "chat_turn", fake_turn)
    response = client.post("/api/chat/stream", json={"message": "Lunch ideas"})
    assert response.status_code == 200
    assert response.text.index("event: tool") < response.text.index("event: delta")
    assert "event: done" in response.text

