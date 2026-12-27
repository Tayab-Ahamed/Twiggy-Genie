export async function streamChat(payload, onEvent, { connectionTimeoutMs = 20000, idleTimeoutMs = 20000 } = {}) {
  const requestKey = crypto.randomUUID();
  let failures = 0, pending = 0;
  for (;;) {
    try { return await attemptChat(payload, onEvent, requestKey, connectionTimeoutMs, idleTimeoutMs); }
    catch (error) {
      if (error.status === 202 && pending++ < 60) {
        await new Promise((resolve) => setTimeout(resolve, 500));
        continue;
      }
      if (failures++ >= 1 || error.status || error.serverError) throw error;
      onEvent("reset", {});
    }
  }
}

async function attemptChat(payload, onEvent, requestKey, connectionTimeoutMs, idleTimeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), connectionTimeoutMs);
  try {
    const response = await fetch("/api/chat/stream", { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "Accept": "text/event-stream", "Idempotency-Key": requestKey },
      body: JSON.stringify(payload), signal: controller.signal });
    clearTimeout(timer);
    if (response.status === 202 && response.headers.get("X-Request-State") === "pending") {
      const error = new Error("Your request is still processing. Check your saved conversation before sending again.");
      error.status = 202;
      throw error;
    }
    if (!response.ok) {
      const error = new Error(response.status === 401 ? "Your session ended." : "The conversation could not be reached. Check your saved cart before trying again.");
      error.status = response.status;
      throw error;
    }
    await readChatStream(response, onEvent, { idleTimeoutMs });
  } catch (error) {
    controller.abort();
    if (error.name === "AbortError") throw new Error("The connection took too long. Reload your saved conversation and cart before sending again.");
    throw error;
  } finally { clearTimeout(timer); }
}

export async function readChatStream(response, onEvent, { idleTimeoutMs = 20000 } = {}) {
  if (!response.body) throw new Error("The reply could not be opened. Reload the conversation to check your cart.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let complete = false;
  try {
    while (true) {
      let timer;
      let chunk;
      try {
        chunk = await Promise.race([reader.read(), new Promise((_resolve, reject) => {
          timer = setTimeout(() => reject(new Error("The reply stopped arriving. Reload your saved conversation and cart before sending again.")), idleTimeoutMs);
        })]);
      } finally { clearTimeout(timer); }
      const { value, done } = chunk;
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() || "";
      for (const frame of frames) {
        const lines = frame.split(/\r?\n/);
        const event = lines.find((line) => line.startsWith("event: "))?.slice(7);
        const raw = lines.filter((line) => line.startsWith("data: ")).map((line) => line.slice(6)).join("\n");
        if (!event || !raw) continue;
        const data = JSON.parse(raw);
        if (event === "error") {
          const error = new Error(data.message || "The reply was interrupted.");
          error.serverError = true;
          throw error;
        }
        if (event === "done") complete = true;
        onEvent(event, data);
        if (complete) return;
      }
    }
    if (!complete) throw new Error("The connection ended before the reply finished. Reload the conversation to check what was saved.");
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
