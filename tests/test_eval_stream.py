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
