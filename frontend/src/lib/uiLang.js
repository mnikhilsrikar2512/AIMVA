// The language the owner reads AIMVA in, kept on this device. Its own small file: every page needs it, but only
// sign-up needs the long texts in setupCopy.js.
const KEY = "aimva_ui_lang";

export const UI_LANGS = [["en", "English"], ["hi", "हिन्दी"], ["te", "తెలుగు"], ["ta", "தமிழ்"]];

export function readUiLang() {
  try { const v = localStorage.getItem(KEY); return UI_LANGS.some(([code]) => code === v) ? v : "en"; } catch { return "en"; }
}

export function saveUiLang(code) {
  try { localStorage.setItem(KEY, code); } catch { /* private window: the choice lasts for this visit */ }
  document.documentElement.lang = code;
  window.dispatchEvent(new Event("aimva:lang"));  // app screens follow at once (lib/i18n.js)
}
