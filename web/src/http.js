export async function api(path, options = {}, timeoutMs = 20000) {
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
  return data;
}
