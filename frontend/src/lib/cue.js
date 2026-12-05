// Tell the floating mascot what is happening. cueMascot("busy", "Working…") holds until the next cue; pass ms to
// fall back after a while; cueMascot(null) clears it. Any module can call this; the mascot listens.
export function cueMascot(mood, say = null, ms = 0) {
  window.dispatchEvent(new CustomEvent("aimva:mascot", { detail: mood ? { mood, say, ms } : null }));
}
