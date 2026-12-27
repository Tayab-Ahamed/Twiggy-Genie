export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { credentials: "same-origin", ...options,
      headers: { "Content-Type": "application/json", ...options.headers } });
  } catch {
    throw new Error("Connection lost. Check your internet connection and try again.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    let detail = data.detail;
    if (Array.isArray(detail)) detail = detail.map((item) => item.msg).join(". ");
    const error = new Error(typeof detail === "string" ? detail : "We couldn't complete that request. Please try again.");
    error.status = response.status;
    throw error;
  }
  return data;
}
