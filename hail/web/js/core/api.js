// Authenticated API access. Every request carries the session cookie; mutating requests also carry the CSRF token.
let csrf = null;
export const setCsrf = (t) => { csrf = t; };

export class ApiError extends Error {
  constructor(status, code, detail) {
    super(detail || `request failed (${status})`);
    this.status = status;
    this.code = code || "error";
  }
}

export async function api(method, path, body) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (csrf && method !== "GET") headers["X-CSRF-Token"] = csrf;
  let r;
  try {
    r = await fetch(path, { method, headers, credentials: "same-origin",
                            body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (exc) {
    throw new ApiError(0, "network", "backend unreachable");
  }
  if (r.status === 401) {
    window.dispatchEvent(new CustomEvent("tm:unauthorized"));
    throw new ApiError(401, "unauthenticated", "session expired — sign in again");
  }
  let data = null;
  try { data = await r.json(); } catch (e) { /* non-JSON */ }
  if (!r.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : (data?.detail ? JSON.stringify(data.detail) : r.statusText);
    throw new ApiError(r.status, data?.code, detail);
  }
  return data;
}

export const describe = (err) => (err instanceof ApiError ? err.message : String(err?.message || err));

/** Poll `fn` while the page is visible; returns a stop function. Errors are passed to `onError` (never thrown). */
export function poll(fn, ms, { immediate = true, onError = null } = {}) {
  let stopped = false, timer = null;
  const tick = async () => {
    if (stopped) return;
    if (document.visibilityState === "visible") {
      try { await fn(); } catch (err) { if (onError) onError(err); }
    }
    if (!stopped) timer = setTimeout(tick, ms);
  };
  if (immediate) tick(); else timer = setTimeout(tick, ms);
  return () => { stopped = true; if (timer) clearTimeout(timer); };
}
