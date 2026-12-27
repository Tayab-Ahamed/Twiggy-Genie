// Exercise the actual browser transport against production, with lost responses.
import assert from "node:assert/strict";
import { writeFile } from "node:fs/promises";
import { api } from "../web/src/http.js";
import { streamChat } from "../web/src/chat-stream.js";

const [origin, output, countText = "20"] = process.argv.slice(2);
const count = Number(countText);
if (!origin || !output || !Number.isInteger(count) || count < 1 || count > 40) {
  throw new Error("Usage: node scripts/probe_web_transport.mjs ORIGIN OUTPUT [1..40]");
}
const nativeFetch = globalThis.fetch;
const rows = [];
for (let index = 0; index < count; index += 1) {
  const started = Date.now();
  const row = { id: index, success: false, phase: "signup", cart_response_lost: false, chat_response_lost: false, replays: 0 };
  let cookie = "";
  globalThis.fetch = async (path, options = {}) => {
    const headers = new Headers(options.headers);
    if (cookie) headers.set("Cookie", cookie);
    const response = await nativeFetch(new URL(path, origin), { ...options, headers });
    for (const value of response.headers.getSetCookie()) {
      if (value.startsWith("twiggy_session=")) cookie = value.split(";")[0];
    }
    if (response.headers.get("X-Request-State") === "replayed") row.replays += 1;
    if (path === "/api/cart/items" && options.method === "POST" && response.ok && !row.cart_response_lost) {
      await response.arrayBuffer(); // The server accepted it; the caller loses the result.
      row.cart_response_lost = true;
      throw new TypeError("Injected lost cart response");
    }
    if (path === "/api/chat/stream" && response.ok && response.status !== 202 && !row.chat_response_lost) {
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      return new Response(new ReadableStream({
        async start(controller) {
          let text = "";
          try {
            for (;;) {
              const chunk = await reader.read();
              if (chunk.done) {
                controller.enqueue(new TextEncoder().encode(text));
                controller.close();
                return;
              }
              text += decoder.decode(chunk.value, { stream: true });
              const delta = text.indexOf("event: delta\n");
              const end = delta < 0 ? -1 : text.indexOf("\n\n", delta);
              if (end >= 0) {
                // Cut before completion even if the network coalesced all frames.
                controller.enqueue(new TextEncoder().encode(text.slice(0, end + 2)));
                row.chat_response_lost = true;
                controller.close();
                await reader.cancel();
                return;
              }
            }
          } catch (error) {
            controller.error(error);
          }
        },
        async cancel() { await reader.cancel(); },
      }), { status: response.status, headers: response.headers });
    }
    return response;
  };
  try {
    await api("/api/auth/signup", { method: "POST", body: JSON.stringify({
      email: `web-delivery-${crypto.randomUUID()}@example.test`,
      password: crypto.randomUUID(), city: "Bengaluru",
    }) });
    let reply = "", completions = 0, resets = 0;
    row.phase = "chat";
    await streamChat({ message: "hello" }, (event, data) => {
      if (event === "reset") { reply = ""; resets += 1; }
      if (event === "delta") reply += data.text;
      if (event === "done") completions += 1;
    });
    assert.equal(completions, 1);
    assert.equal(resets, 1);
    const saved = await api("/api/chat/latest");
    assert.equal(saved.messages.length, 2);
    assert.equal(reply.trim(), saved.messages[1].text.trim());
    row.phase = "cart";
    await api("/api/cart/items", { method: "POST", body: JSON.stringify({ dish_id: "D0001" }) });
    const cart = await api("/api/cart");
    assert.equal(cart.items.length, 1);
    assert.equal(cart.items[0].quantity, 1);
    assert.equal(cart.total, 343);
    assert.ok(row.cart_response_lost && row.chat_response_lost && row.replays >= 2);
    row.phase = "logout";
    await api("/api/auth/logout", { method: "POST" });
    await assert.rejects(api("/api/auth/profile"), (error) => error.status === 401);
    row.success = true;
    row.phase = "completed";
  } catch (error) { row.error = error.name; row.message = error.message.slice(0, 200); }
  row.seconds = (Date.now() - started) / 1000;
  rows.push(row);
  console.log(JSON.stringify(row));
}
globalThis.fetch = nativeFetch;
const report = { origin, journeys: rows.length, passed: rows.filter((row) => row.success).length,
  injected_cart_losses: rows.filter((row) => row.cart_response_lost).length,
  injected_chat_losses: rows.filter((row) => row.chat_response_lost).length, results: rows };
await writeFile(output, JSON.stringify(report, null, 2) + "\n");
if (report.passed !== count) process.exitCode = 1;
