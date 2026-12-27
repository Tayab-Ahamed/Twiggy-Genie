export async function api(path, options = {}, timeoutMs = 20000) {
  const method = (options.method || "GET").toUpperCase();
  const keyed = !path.startsWith("/api/auth/") && path !== "/api/eval/token" && ["POST", "PATCH"].includes(method);
  const headers = { "Content-Type": "application/json", ...options.headers };
  if (keyed) headers["Idempotency-Key"] = crypto.randomUUID();
  let failures = 0, pending = 0;
  for (;;) {
    try { return await request(path, { ...options, headers }, timeoutMs); }
    catch (error) {
      if (keyed && error.status === 202 && pending++ < 60) {
        await new Promise((resolve) => setTimeout(resolve, 500));
        continue;
      }
      const safeRetry = keyed || method === "GET" || path === "/api/auth/logout";
      if (failures++ >= 1 || error.status || !safeRetry || options.signal?.aborted) throw error;
    }
  }
}

async function request(path, options, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const signal = options.signal ? AbortSignal.any([options.signal, controller.signal]) : controller.signal;
  let response, data;
  try {
    response = await fetch(path, { credentials: "same-origin", ...options,
      signal, headers: { "Content-Type": "application/json", ...options.headers } });
    data = await response.json();
  } catch {
    throw new Error(controller.signal.aborted
      ? "That request timed out. Reload the page to check what was saved before trying again."
      : "The connection was interrupted. Reload the page to check what was saved.");
  } finally { clearTimeout(timer); }
  if (!response.ok) {
    let detail = data.detail;
    if (Array.isArray(detail)) detail = detail.map((item) => item.msg).join(". ");
    const error = new Error(typeof detail === "string" ? detail : "We couldn't complete that request. Please try again.");
    error.status = response.status;
    throw error;
  }
  if (response.status === 202 && response.headers.get("X-Request-State") === "pending") {
    const error = new Error("Your request is still processing. Check your saved cart and conversation before starting again.");
    error.status = 202;
    throw error;
  }
  return data;
}
