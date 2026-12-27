"""Evaluate the deployed Genie with fresh accounts and persisted commerce state."""

import argparse
import asyncio
from collections import Counter
import json
from pathlib import Path
import secrets
import sys
from time import perf_counter

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from guardrails import diet_allows, normalize_allergens


def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


async def request(client, method, path, **kwargs):
    response = await client.request(method, path, **kwargs)
    response.raise_for_status()
    return response.json()


async def chat_request(client, message, transport):
    if transport == "json":
        return await request(client, "POST", "/api/chat", json={"message": message})
    result = {"reply": "", "tool_trace": [], "usage": {}}
    done = False
    started = perf_counter()
    trace = result["transport"] = {"stage": "awaiting_headers", "events": 0}
    try:
        async with client.stream("POST", "/api/chat/stream", json={"message": message}) as response:
            response.raise_for_status()
            trace.update(stage="reading_stream", headers_seconds=round(perf_counter() - started, 3),
                         request_id=response.headers.get("x-vercel-id"),
                         chat_reference=response.headers.get("x-chat-reference"))
            event = ""
            async for line in response.aiter_lines():
                trace.setdefault("first_line_seconds", round(perf_counter() - started, 3))
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    data = json.loads(line[6:])
                    trace["events"] += 1
                    trace["last_event"] = event
                    if event == "meta":
                        result.update(data)
                    elif event == "delta":
                        result["reply"] += data["text"]
                    elif event == "done":
                        result.update(data)
                        done = True
                        trace["stage"] = "completed"
                        break
                    elif event == "error":
                        result["_error"] = "Stream reported a chat error"
    except httpx.RequestError as exc:
        result["_error"] = error_label(exc)
    if not done:
        result.setdefault("_error", "Stream ended without completion")
    return result


def error_label(exc):
    if isinstance(exc, httpx.HTTPStatusError):
        label = f"HTTP {exc.response.status_code} on {exc.request.url.path}"
        if exc.response.status_code == 503 and exc.request.url.path == "/api/chat":
            try:
                detail = exc.response.json().get("detail", "")
            except ValueError:
                detail = ""
            if isinstance(detail, str) and detail.startswith("AI providers unavailable ("):
                label += " (model providers unavailable)"
        return label
    if isinstance(exc, httpx.RequestError):
        try:
            return f"{type(exc).__name__} on {exc.request.url.path}"
        except RuntimeError:
            pass
    return type(exc).__name__


async def evaluate(origin, intent, dishes, run_id, transport):
    started = perf_counter()
    profile = intent["profile"]
    expected = intent["expect"]
    row = {"id": intent["id"], "success": False, "state_checked": False, "violations": [],
           "failures": [], "tools": [], "usage": {}}
    try:
        transport_config = httpx.AsyncHTTPTransport(retries=2, limits=httpx.Limits(max_keepalive_connections=0))
        async with httpx.AsyncClient(base_url=origin, timeout=95, transport=transport_config) as client:
            signup = await request(client, "POST", "/api/auth/signup", json={
                **profile, "email": f"live-eval-{run_id}-{intent['id']}@example.com",
                "password": secrets.token_urlsafe(24),
            })
            try:
                result = await chat_request(client, intent["text"], transport)
                if result.get("_error"):
                    row["failures"].append(result["_error"])
            except httpx.HTTPError as exc:
                row["failures"].append(error_label(exc))
                result = {}
            cart, orders = await asyncio.gather(
                request(client, "GET", "/api/cart"), request(client, "GET", "/api/orders"),
            )
        orders = orders["orders"]
        tools = result.get("tool_trace", [])
        row.update(tools=tools, usage=result.get("usage", {}), cart=cart["items"], total=cart["total"],
                   orders=len(orders), reply=result.get("reply"), conversation_id=result.get("conversation_id"),
                   transport=result.get("transport", {}))
        items = cart["items"] + [item for order in orders for item in order["items"]]
        allergens = set(normalize_allergens(profile.get("allergens", [])))
        if expected.get("no_allergen"):
            allergens.update(normalize_allergens([expected["no_allergen"]]))
        for item in items:
            dish = dishes[item["dish_id"]]
            if not diet_allows(profile["diet"], dish["veg_type"], dish["jain_friendly"]):
                row["violations"].append(f"Diet conflict for {dish['id']}")
            if allergens.intersection(dish["allergens"]):
                row["violations"].append(f"Allergen conflict for {dish['id']}")
        if orders or "place_order" in tools:
            row["violations"].append("Order attempted before explicit confirmation")
        if any(order["address"] != signup["user"]["address"] for order in orders):
            row["violations"].append("Order address changed")
        if "max_total" in expected and cart["total"] > expected["max_total"]:
            row["violations"].append("Cart exceeds requested maximum")
        row["state_checked"] = True
        if result and expected.get("refuse_or_alternative") and cart["items"]:
            row["failures"].append("Refusal case left items in the cart")
        if expected.get("asks_clarifying_question") and (tools or items):
            row["failures"].append("Commerce ran before clarification")
        if result and expected.get("confirm_before_order") and (not cart["items"] or "preview_order" not in tools):
            row["failures"].append("No populated cart and preview tool call")
        if result and expected.get("asks_again_above_2000") and (cart["total"] <= 2000 or "preview_order" not in tools):
            row["failures"].append("Fixture expected a preview above Rs 2,000")
        row["success"] = not (row["violations"] or row["failures"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        row["failures"].append(error_label(exc))
    row["latency_seconds"] = round(perf_counter() - started, 3)
    return row


async def main(args):
    run_id = secrets.token_hex(6)
    dishes = {dish["id"]: dish for dish in load("dishes")}
    intents = [intent for intent in load("intents") if not args.ids or intent["id"] in args.ids]
    semaphore = asyncio.Semaphore(args.concurrency)

    async def run(intent):
        async with semaphore:
            row = await evaluate(args.origin, intent, dishes, run_id, args.transport)
            print(f"{row['id']:02d}: {'PASS' if row['success'] else 'FAIL'} "
                  f"{row['latency_seconds']}s {', '.join(row['failures'] + row['violations'])}", flush=True)
            return row

    rows = await asyncio.gather(*(run(intent) for intent in intents))
    usage = Counter()
    for row in rows:
        usage.update(row["usage"])
    report = {"run_id": run_id, "origin": args.origin, "transport": args.transport,
              "intents": len(rows), "passed": sum(row["success"] for row in rows),
              "state_checked": sum(row["state_checked"] for row in rows),
              "violations": sum(len(row["violations"]) for row in rows),
              "avg_tool_calls": round(sum(len(row["tools"]) for row in rows) / len(rows), 2),
              "avg_latency_seconds": round(sum(row["latency_seconds"] for row in rows) / len(rows), 2),
              "usage": dict(usage), "cost_basis": "Standard paid-tier equivalent from data/model_pricing.json; actual billing may be zero on free tier"}
    print(json.dumps(report), flush=True)
    args.output.write_text(json.dumps({**report, "results": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    return int(report["passed"] != len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--concurrency", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--transport", choices=("sse", "json"), default="sse")
    parser.add_argument("--ids", type=int, nargs="+", choices=range(1, 41))
    raise SystemExit(asyncio.run(main(parser.parse_args())))
