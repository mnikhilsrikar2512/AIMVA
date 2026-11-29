import { useEffect, useRef, useState } from "react";
import { get } from "../lib/api";

// The bot check (backend app/captcha.py: Cloudflare Turnstile). Renders nothing until the server has keys, so forms
// work exactly as before while it is off. Usually invisible; a puzzle only appears when the visitor looks like a bot.
const SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
let siteKeyPromise;
let scriptPromise;

const siteKey = () => (siteKeyPromise ||= get("/api/auth/captcha").then((d) => d.site_key || "").catch(() => ""));
const loadScript = () => (scriptPromise ||= new Promise((resolve, reject) => {
  if (window.turnstile) return resolve(window.turnstile);
  const s = document.createElement("script");
  s.src = SCRIPT;
  s.async = true;
  s.onload = () => resolve(window.turnstile);
  s.onerror = () => { scriptPromise = null; reject(new Error("captcha script failed")); };
  document.head.appendChild(s);
}));

/**
 * <Captcha onToken={setToken} resetKey={n} />: calls onToken(token) when the check passes, onToken("") when it
 * expires. Change resetKey to get a fresh check after a failed submit (each answer works once).
 */
export function Captcha({ onToken, resetKey = 0, className = "" }) {
  const box = useRef(null);
  const widget = useRef(null);
  const [key, setKey] = useState("");
  useEffect(() => { let alive = true; siteKey().then((k) => alive && setKey(k)); return () => { alive = false; }; }, []);
  useEffect(() => {
    if (!key || !box.current) return undefined;
    let alive = true;
    loadScript().then((ts) => {
      if (!alive || !box.current || !ts) return;
      widget.current = ts.render(box.current, {
        sitekey: key, appearance: "interaction-only",
        callback: (t) => onToken(t), "expired-callback": () => onToken(""), "error-callback": () => onToken(""),
      });
    }).catch(() => {});
    return () => {
      alive = false;
      try { if (widget.current != null) window.turnstile?.remove(widget.current); } catch { /* already gone */ }
      widget.current = null;
    };
  }, [key, resetKey]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!key) return null;
  return <div ref={box} className={className} />;
}
