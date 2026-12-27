import asyncio

import httpx

from scripts.eval import chat_request


def test_evaluator_reads_streamed_usage_and_rejects_truncated_answers():
    async def run(body):
        transport = httpx.MockTransport(lambda request: httpx.Response(200, text=body))
        async with httpx.AsyncClient(base_url="https://example.test", transport=transport) as client:
            return await chat_request(client, "Lunch under 300", "sse")

    partial = "event: delta\ndata: {\"text\":\"Here are options.\"}\n\n"
    result = asyncio.run(run(partial))
    assert result["_error"] == "Stream ended without completion"
    complete = partial + 'event: done\ndata: {"tool_trace":["search_restaurants"],"usage":{"input_tokens":12}}\n\n'
    result = asyncio.run(run(complete))
    assert "_error" not in result
    assert result["tool_trace"] == ["search_restaurants"]
    assert result["usage"]["input_tokens"] == 12


def test_evaluator_finishes_when_done_arrives_before_connection_close():
    class OpenStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'event: done\ndata: {"tool_trace":[],"usage":{"input_tokens":12}}\n\n'
            await asyncio.Event().wait()

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=OpenStream()))
        async with httpx.AsyncClient(base_url="https://example.test", transport=transport) as client:
            return await asyncio.wait_for(chat_request(client, "Lunch", "sse"), timeout=0.2)

    result = asyncio.run(run())
    assert result["usage"]["input_tokens"] == 12 and "_error" not in result


def test_evaluator_keeps_transport_evidence_when_a_stream_times_out():
    class InterruptedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'event: meta\ndata: {"conversation_id":"saved-conversation"}\n\n'
            raise httpx.ReadTimeout("private diagnostic", request=httpx.Request(
                "POST", "https://example.test/api/chat/stream?private=value"))

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(
            200, headers={"x-vercel-id": "test-request"}, stream=InterruptedStream()))
        async with httpx.AsyncClient(base_url="https://example.test", transport=transport) as client:
            return await chat_request(client, "Lunch", "sse")

    result = asyncio.run(run())
    assert result["_error"] == "ReadTimeout on /api/chat/stream"
    assert result["conversation_id"] == "saved-conversation"
    assert result["transport"]["stage"] == "reading_stream"
    assert result["transport"]["request_id"] == "test-request"
    assert result["transport"]["last_event"] == "meta"
    assert "private" not in str(result)
