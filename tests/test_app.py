def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_public_walkthrough_supports_streaming_video_ranges(client):
    page = client.get("/walkthrough")
    assert page.status_code == 200 and "no-store" in page.headers["cache-control"]
    assert "/media/twiggy-walkthrough.mp4" in page.text
    response = client.get("/media/twiggy-walkthrough.mp4", headers={"Range": "bytes=0-31"})
    assert response.status_code == 206 and len(response.content) == 32
    assert response.headers["content-range"].startswith("bytes 0-31/")
    assert response.headers["content-type"] == "video/mp4"
    assert b"ftyp" in response.content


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


def test_slow_database_work_does_not_stop_stream_heartbeats(client, monkeypatch):
    import asyncio
    import time
    import threading
    import uuid
    import api
    import genie
    from db import SessionLocal
    from models import User

    user_id = client.post("/api/auth/signup", json={
        "email": f"slow-stream-{uuid.uuid4().hex}@example.test", "password": "stream-test-pass",
    }).json()["user"]["id"]

    finished = threading.Event()

    async def slow_turn(db, user, message, conversation_id=None, on_event=None):
        # Represents a blocking driver call, rather than an asynchronous provider wait.
        time.sleep(0.8)
        finished.set()
        return {"conversation_id": "slow-test", "reply": "Ready.", "tool_trace": []}

    monkeypatch.setattr(genie, "chat_turn", slow_turn)

    async def inspect():
        with SessionLocal() as db:
            response = await api.chat_stream(api.ChatRequest(message="hello"), db, db.get(User, user_id))
            iterator = response.body_iterator
            first = await anext(iterator)
            blocked_until_finished = finished.is_set()
            await iterator.aclose()
            assert first.startswith(": waiting") and not blocked_until_finished, "Database work blocked the heartbeat until the reply finished"

    asyncio.run(inspect())


def test_disconnected_stream_cancels_worker_before_more_tools(client, monkeypatch):
    import asyncio
    import threading
    import uuid
    import api
    import genie
    from db import SessionLocal
    from models import User

    user_id = client.post("/api/auth/signup", json={
        "email": f"cancel-stream-{uuid.uuid4().hex}@example.test", "password": "stream-test-pass",
    }).json()["user"]["id"]
    cancelled = threading.Event()
    later_tools = []

    async def waiting_turn(db, user, message, conversation_id=None, on_event=None):
        try:
            await on_event({"tool": "search_restaurants", "state": "started"})
            await asyncio.sleep(30)
            later_tools.append("add_to_cart")
        finally:
            cancelled.set()

    monkeypatch.setattr(genie, "chat_turn", waiting_turn)

    async def inspect():
        with SessionLocal() as db:
            response = await api.chat_stream(api.ChatRequest(message="lunch"), db, db.get(User, user_id))
            iterator = response.body_iterator
            assert "event: tool" in await anext(iterator)
            await iterator.aclose()
        assert cancelled.is_set() and not later_tools

    asyncio.run(inspect())


def test_stream_does_not_expose_database_error_details(client, monkeypatch):
    import uuid
    import genie

    client.post("/api/auth/signup", json={
        "email": f"error-stream-{uuid.uuid4().hex}@example.test", "password": "stream-test-pass",
    })

    async def failed_turn(*args, **kwargs):
        raise ValueError("private-driver-diagnostic")

    monkeypatch.setattr(genie, "chat_turn", failed_turn)
    response = client.post("/api/chat/stream", json={"message": "lunch"})
    assert "event: error" in response.text and "event: done" not in response.text
    assert "private-driver-diagnostic" not in response.text


def test_slow_mcp_authentication_does_not_block_other_requests(monkeypatch):
    import asyncio
    import threading
    import time
    import mcp_server

    finished = threading.Event()

    def slow_lookup(db, token):
        time.sleep(0.2)
        finished.set()
        return None

    monkeypatch.setattr(mcp_server, "user_for_api_token", slow_lookup)

    async def inspect():
        task = asyncio.create_task(mcp_server.Verifier().verify_token("test-token"))
        await asyncio.sleep(0.02)
        blocked_until_finished = finished.is_set()
        assert await task is None
        assert not blocked_until_finished

    asyncio.run(inspect())

