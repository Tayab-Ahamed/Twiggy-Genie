import test from "node:test";
import assert from "node:assert/strict";
import { api } from "./http.js";

test("a stalled mutation retries delivery with the same receipt key", { timeout: 1000 }, async (t) => {
  let calls = 0;
  const keys = [];
  t.mock.method(globalThis, "fetch", (_path, options) => {
    calls += 1;
    keys.push(options.headers["Idempotency-Key"]);
    return new Promise((_resolve, reject) => options.signal.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError"))));
  });
  await assert.rejects(api("/api/cart/items", { method: "POST", body: "{}" }, 10), /Reload.*saved/);
  assert.equal(calls, 2);
  assert.ok(keys[0]);
  assert.equal(keys[0], keys[1]);
});

test("an unreadable response never counts as a successful cart change", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response("incomplete JSON", { status: 200 }));
  await assert.rejects(api("/api/cart/items", { method: "POST" }), /interrupted/);
});

test("validation errors retain their message and authentication status", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: "Not authenticated" }), { status: 401 }));
  await assert.rejects(api("/api/cart"), (error) => error.status === 401 && error.message === "Not authenticated");
});

test("a lost cart response is retrieved with the same request key", async (t) => {
  const keys = [];
  t.mock.method(globalThis, "fetch", async (_path, options) => {
    keys.push(options.headers["Idempotency-Key"]);
    if (keys.length === 1) throw new TypeError("connection reset");
    return new Response(JSON.stringify({ items: [{ quantity: 1 }] }));
  });
  const result = await api("/api/cart/items", { method: "POST", body: "{}" });
  assert.equal(result.items[0].quantity, 1);
  assert.equal(keys.length, 2);
  assert.equal(keys[0], keys[1]);
});
