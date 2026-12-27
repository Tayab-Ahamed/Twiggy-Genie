import test from "node:test";
import assert from "node:assert/strict";
import { readChatStream, streamChat } from "./chat-stream.js";

function response(text, chunkSize = 7) {
  const bytes = new TextEncoder().encode(text);
  return new Response(new ReadableStream({ start(controller) {
    for (let at = 0; at < bytes.length; at += chunkSize) controller.enqueue(bytes.slice(at, at + chunkSize));
    controller.close();
  } }));
}

test("reads split UTF-8 and CRLF frames while ignoring heartbeats", async () => {
  const events = [];
  await readChatStream(response(': waiting\r\n\r\nevent: delta\r\ndata: {"text":"₹343 · dosa"}\r\n\r\nevent: done\r\ndata: {"tool_trace":[]}\r\n\r\n', 1),
    (name, data) => events.push([name, data]));
  assert.equal(events[0][1].text, "₹343 · dosa");
  assert.equal(events.at(-1)[0], "done");
});

test("does not treat a truncated reply as success", async () => {
  await assert.rejects(readChatStream(response('event: delta\ndata: {"text":"Reviewing"}\n\n'), () => {}), /before the reply finished/);
});

test("surfaces a server error without replaying the request", async () => {
  const events = [];
  await assert.rejects(readChatStream(response('event: tool\ndata: {"tool":"add_to_cart","state":"completed"}\n\nevent: error\ndata: {"message":"Provider unavailable"}\n\n'),
    (name) => events.push(name)), /Provider unavailable/);
  assert.deepEqual(events, ["tool"]);
});

test("finishes at the completion event even when the connection stays open", { timeout: 1000 }, async () => {
  let cancelled = false;
  const response = new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('event: done\ndata: {"tool_trace":[]}\n\n'));
    },
    cancel() { cancelled = true; },
  }));
  const events = [];
  await readChatStream(response, (name) => events.push(name));
  assert.deepEqual(events, ["done"]);
  assert.equal(cancelled, true);
});

test("a silent interrupted stream releases the reader without replaying it", { timeout: 1000 }, async () => {
  let cancelled = false;
  const response = new Response(new ReadableStream({
    start(controller) { controller.enqueue(new TextEncoder().encode('event: delta\ndata: {"text":"Checking"}\n\n')); },
    cancel() { cancelled = true; },
  }));
  const events = [];
  await assert.rejects(readChatStream(response, (name) => events.push(name), { idleTimeoutMs: 10 }), /stopped arriving.*saved/);
  assert.deepEqual(events, ["delta"]);
  assert.equal(cancelled, true);
});

test("a chat that never receives headers times out without sending twice", { timeout: 1000 }, async (t) => {
  let calls = 0;
  t.mock.method(globalThis, "fetch", (_path, options) => {
    calls += 1;
    return new Promise((_resolve, reject) => options.signal.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError"))));
  });
  await assert.rejects(streamChat({ message: "yes" }, () => {}, { connectionTimeoutMs: 10 }), /saved conversation/);
  assert.equal(calls, 1);
});
