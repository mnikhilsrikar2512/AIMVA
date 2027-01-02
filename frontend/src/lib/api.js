import { cueMascot } from "./cue";
import { tr } from "./i18n";
import { limitMessage } from "./limits";
// Thin fetch wrapper: same-origin /api (Vite proxies to FastAPI in dev), cookie session.
export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

// Owners read these: plain words that say what to do, never server or provider talk (layman walkthrough
// 2026-11-29: "Can't reach the AIMVA server. Is the backend running?" and a raw "AI provider timed out").
export const OFFLINE = "We couldn't reach AIMVA. Check your internet and try again.";
const TECHNICAL = /\b(?:provider|backend|server error|internal|exception|traceback|timed? ?out|timeout|gateway|upstream|api key|token|http \d{3}|status code)\b/i;

export function plainError(detail, status) {
  if (Array.isArray(detail)) return "Please check what you typed and try again.";
  const text = typeof detail === "string" ? detail.trim() : "";
  if (status >= 500 && (!text || TECHNICAL.test(text))) {
    return /timed? ?out|timeout/i.test(text) ? "That took too long. Please try again." : "Something went wrong on our side. Please try again in a minute.";
  }
  if (text) return text;
  if (status === 404) return "We couldn't find that. It may have been deleted.";
  return "That didn't work. Please try again.";
}

// Guardrail: the same write (method + path + body) fired again while the first is still in flight returns the first
// request's promise instead of sending a duplicate. Double-clicks can't create two campaigns or send two messages.
const inflight = new Map();

// Opening an app address: index.html already asked for what the first screen needs while the code downloaded
// (scripts/first-load.mjs). The screen picks the answers up here. They serve only the moment the page opens (every part
// that asks within a second and a half of the first), and any change drops them.
const early = window.__early || {};
const usedUntil = {};
function fromEarly(path) {
  if (!early[path]) return null;
  usedUntil[path] ??= Date.now() + 1500;
  if (Date.now() > usedUntil[path]) { delete early[path]; return null; }
  return early[path];
}
/** That answer, when it is already here: the screen can start with it instead of drawing a loading state first. */
export function answered(path) {
  const text = path && fromEarly(path)?.text;
  return text ? JSON.parse(text) : undefined;
}

export function api(path, opts = {}) {
  const method = opts.method || "GET";
  if (method === "GET") return watched(request(path, opts), false);
  for (const p in early) delete early[p];
  if (opts.form) return watched(request(path, opts), false);
  const key = `${method} ${path} ${opts.body === undefined ? "" : JSON.stringify(opts.body)}`;
  if (inflight.has(key)) return inflight.get(key);
  const p = watched(request(path, opts), true).then((d) => { if (METERED.test(path)) usageChanged(); return d; })
    .finally(() => inflight.delete(key));
  inflight.set(key, p);
  return p;
}

// Work that counts toward the pictures, videos or call-minutes limits: the usage shown on screen refreshes after it.
const METERED = /^\/api\/(content\/(image|video)|voice\/(agents\/\d+\/calls|calls\/\d+\/end))/;
const usageChanged = (limit = null) => window.dispatchEvent(new CustomEvent("aimva:usage", { detail: { limit } }));

// The mascot mirrors what the app is doing: busy while a change is saving, cheer when it lands, sorry when it fails.
function watched(promise, change) {
  if (change) cueMascot("busy", "Working on it…");
  return promise.then(
    (data) => { if (change) cueMascot("cheer", tr("Done!"), 2500); return data; },
    (e) => {  // a limit isn't a mistake: he rests until it opens up instead of looking sorry
      cueMascot(e?.data?.limit ? "sit" : "sorry", String(e?.message || "That didn't work.").slice(0, 90), 5000);
      throw e;
    },
  );
}

async function request(path, { method = "GET", body, form } = {}) {
  const opts = { method, credentials: "include", headers: {} };
  if (form) {
    opts.body = form;
  } else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await ((method === "GET" && fromEarly(path)?.then((r) => r.clone()).catch(() => fetch(path, opts))) || fetch(path, opts));
  } catch {
    throw new ApiError(OFFLINE, 0);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // A 5xx with no JSON detail comes from a proxy or gateway, not from the API, so the server itself is down.
    // Removed from a client's workspace: the app frame switches back to the person's own account.
    if (res.status === 403 && /access to that workspace/i.test(String(data.detail || ""))) {
      window.dispatchEvent(new CustomEvent("aimva:workspace-lost"));
    }
    // A usage limit stopped it: say when more opens up, in the owner's own time zone, and let the screens catch up.
    if (data.limit && (res.status === 429 || res.status === 402)) {
      usageChanged(data.limit);
      throw new ApiError(limitMessage(data.limit) || plainError(data.detail, res.status), res.status, data);
    }
    throw new ApiError(plainError(data.detail, res.status), res.status, data);
  }
  return data;
}

export const get = (p) => api(p);
export const post = (p, body) => api(p, { method: "POST", body: body ?? {} });
export const patch = (p, body) => api(p, { method: "PATCH", body });
export const put = (p, body) => api(p, { method: "PUT", body });
export const del = (p) => api(p, { method: "DELETE" });
