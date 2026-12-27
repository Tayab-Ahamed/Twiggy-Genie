export async function readChatStream(response, onEvent) {
  if (!response.body) throw new Error("The reply could not be opened. Reload the conversation to check your cart.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let complete = false;
  try {
    while (true) {
      const { value, done } = await reader.read();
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
        if (event === "error") throw new Error(data.message || "The reply was interrupted.");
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
