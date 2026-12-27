import test from "node:test";
import assert from "node:assert/strict";
import { api } from "./http.js";

test("a stalled mutation times out once and asks to inspect saved state", { timeout: 1000 }, async (t) => {
  let calls = 0;
  t.mock.method(globalThis, "fetch", (_path, options) => {
    calls += 1;
    return new Promise((_resolve, reject) => options.signal.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError"))));
  });
  await assert.rejects(api("/api/cart/items", { method: "POST", body: "{}" }, 10), /Reload.*saved/);
  assert.equal(calls, 1);
});

test("an unreadable response never counts as a successful cart change", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response("incomplete JSON", { status: 200 }));
  await assert.rejects(api("/api/cart/items", { method: "POST" }), /interrupted/);
});

test("validation errors retain their message and authentication status", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: "Not authenticated" }), { status: 401 }));
  await assert.rejects(api("/api/cart"), (error) => error.status === 401 && error.message === "Not authenticated");
});
