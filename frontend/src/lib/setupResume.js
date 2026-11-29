// Setup in progress, kept in the browser so closing the tab mid-way brings the owner back to the same question
// (layman walkthrough 2026-11-29: after step 1 the account counted as set up, and the other questions and the
// "Your workspace" summary never came back). Cleared when they leave the summary.
const key = (uid) => `aimva_setup_${uid}`;

export function readSetup(uid) {
  if (!uid) return null;
  try { return JSON.parse(localStorage.getItem(key(uid)) || "null"); } catch { return null; }
}

export function saveSetup(uid, state) {
  if (!uid) return;
  try { localStorage.setItem(key(uid), JSON.stringify(state)); } catch { /* storage blocked */ }
}

export function clearSetup(uid) {
  try { localStorage.removeItem(key(uid)); } catch { /* storage blocked */ }
}
