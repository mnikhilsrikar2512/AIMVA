// One-tap WhatsApp connect: Meta's own sign-up popup (Embedded Signup). The owner signs in to Facebook, picks or adds
// a number, and the server finishes the rest (backend/app/wa_connect.py). Nothing here is secret: the app id and
// configuration id are public, and the one-time code is only useful to the server that holds the app secret.
import { get, post } from "./api";

const SDK = "https://connect.facebook.net/en_US/sdk.js";
let sdkPromise = null;

function loadSdk(appId, version) {
  if (window.FB) return Promise.resolve(window.FB);
  if (sdkPromise) return sdkPromise;
  sdkPromise = new Promise((resolve, reject) => {
    window.fbAsyncInit = () => {
      window.FB.init({ appId, version, xfbml: false, autoLogAppEvents: false });
      resolve(window.FB);
    };
    const s = document.createElement("script");
    s.src = SDK;
    s.async = true;
    s.crossOrigin = "anonymous";
    s.onerror = () => { sdkPromise = null; reject(new Error("Facebook didn't load. Check your internet and try again.")); };
    document.body.appendChild(s);
  });
  return sdkPromise;
}

const fromFacebook = (origin) => {
  try { return /(^|\.)facebook\.com$/.test(new URL(origin).hostname); } catch { return false; }
};

let ready = null; // {cfg, FB} once loaded
let preparing = null;

/** Load the popup settings and Facebook's script ahead of the tap: browsers only allow a popup opened straight from
 * a click, so nothing may be awaited between the tap and FB.login. */
export function prepareWhatsAppOneTap() {
  if (ready) return Promise.resolve(ready);
  preparing ||= get("/api/integrations/whatsapp/one-tap").then(async (cfg) => {
    if (!cfg?.available) return null;
    ready = { cfg, FB: await loadSdk(cfg.app_id, cfg.graph_version) };
    return ready;
  }).catch((e) => { preparing = null; throw e; });
  return preparing;
}

/** Open Meta's popup and finish the connection. Call it straight from the tap. Resolves {number, name}, or null if
 * the owner closed the popup. */
export async function connectWhatsAppOneTap() {
  if (!ready) {
    await prepareWhatsAppOneTap();
    throw new Error(ready ? "Facebook is ready now. Tap Connect again." : "Connecting WhatsApp isn't available right now.");
  }
  const { cfg, FB } = ready;
  let session = null;
  let wake = () => {};
  const onMessage = (e) => {
    if (!fromFacebook(e.origin)) return;
    let d;
    try { d = typeof e.data === "string" ? JSON.parse(e.data) : e.data; } catch { return; }
    if (d?.type !== "WA_EMBEDDED_SIGNUP") return;
    session = d;
    wake();
  };
  window.addEventListener("message", onMessage);
  try {
    // FB.login's callback must not be an async function, so the code is handed out through a promise.
    const code = await new Promise((resolve) => {
      FB.login((res) => resolve(res?.authResponse?.code || ""), {
        config_id: cfg.config_id, response_type: "code", override_default_response_type: true,
        extras: { setup: {}, featureType: cfg.feature_type || "", sessionInfoVersion: "3" },
      });
    });
    // The popup's "finished" message and the login answer can arrive in either order: give the message a moment.
    if (!session) await new Promise((r) => { wake = r; setTimeout(r, 4000); });
    const ev = session?.event || "";
    if (!code || ev === "CANCEL" || !ev) return null;
    if (ev === "ERROR") throw new Error("Facebook couldn't finish setting up WhatsApp. Please try again.");
    if (ev === "FINISH_ONLY_WABA" || !session.data?.phone_number_id) {
      throw new Error("Almost there: add a phone number at the last step, then tap Connect again.");
    }
    return await post("/api/integrations/whatsapp/one-tap", {
      code, event: ev, phone_number_id: session.data.phone_number_id, waba_id: session.data.waba_id,
    });
  } finally {
    window.removeEventListener("message", onMessage);
  }
}
