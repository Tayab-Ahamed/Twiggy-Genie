"""Check model-free HTTP delivery with isolated users; never replay a mutation."""

import argparse
import asyncio
import json
from pathlib import Path
import secrets
from time import perf_counter

import httpx


async def journey(origin, index):
    row = {"id": index, "success": False, "phase": "signup"}
    started = perf_counter()
    async with httpx.AsyncClient(base_url=origin, timeout=20) as client:
        try:
            response = await client.post("/api/auth/signup", json={
                "email": f"connection-check-{secrets.token_hex(8)}@example.test",
                "password": secrets.token_urlsafe(24), "city": "Bengaluru",
            })
            response.raise_for_status()
            row["phase"] = "stream"
            row["events"] = []
            async with client.stream("POST", "/api/chat/stream", json={"message": "hello"}) as response:
                response.raise_for_status()
                row["request_id"] = response.headers.get("x-vercel-id")
                row["reference"] = response.headers.get("x-chat-reference")
                async for line in response.aiter_lines():
                    if line.startswith("event: "):
                        row["events"].append(line[7:])
                    if line == "event: done":
                        break
                if not row["events"] or row["events"][-1] != "done":
                    raise ValueError("Missing stream completion")
            row["phase"] = "cart_add"
            response = await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1})
            response.raise_for_status()
            assert response.json()["total"] == 343
            row["phase"] = "cart_read"
            cart = (await client.get("/api/cart")).raise_for_status().json()
            assert len(cart["items"]) == 1 and cart["items"][0]["quantity"] == 1
            row["phase"] = "logout"
            (await client.post("/api/auth/logout")).raise_for_status()
            assert (await client.get("/api/auth/profile")).status_code == 401
            row.update(success=True, phase="completed")
        except (httpx.HTTPError, ValueError, AssertionError) as exc:
            row["error"] = type(exc).__name__
            # Observe saved state, without retrying the failed POST.
            try:
                saved = (await client.get("/api/chat/latest")).raise_for_status().json()
                row["saved_messages"] = len(saved["messages"])
                cart = (await client.get("/api/cart")).raise_for_status().json()
                row["saved_items"] = len(cart["items"])
            except (httpx.HTTPError, ValueError, KeyError):
                row["state_check_failed"] = True
    row["seconds"] = round(perf_counter() - started, 3)
    print(json.dumps(row), flush=True)
    return row


async def main(args):
    semaphore = asyncio.Semaphore(args.concurrency)

    async def run(index):
        async with semaphore:
            return await journey(args.origin, index)

    rows = await asyncio.gather(*(run(index) for index in range(args.count)))
    report = {"origin": args.origin, "journeys": len(rows), "passed": sum(row["success"] for row in rows),
              "concurrency": args.concurrency, "model_calls": 0, "mutation_replays": 0, "results": rows}
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return int(report["passed"] != len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--count", type=int, choices=range(1, 41), default=12)
    parser.add_argument("--concurrency", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(asyncio.run(main(parser.parse_args())))
