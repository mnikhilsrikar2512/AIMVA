// Design drift check. Plain Node, no dependencies.
// Fails on typo'd tone classes (e.g. bg-lavender0), removed alias tokens,
// or more hex literals / text-[Npx] sizes than the recorded baseline.
// components/marketing/ is skipped: the marketing site has its own palette.
// A file whose text contains "design-check: allow-file" is skipped (e.g. mock-ups of other apps' screens),
// and so is any line containing "design-check: allow" (e.g. a tiny fixed-size badge).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

// Counts recorded 2026-12-03. Lower these when you remove literals; never raise them.
const BASELINE = { hex: 138, px: 0 };
const REMOVED = ["faint", "brand-2", "peach", "lavender", "accent-on-dark"];

const root = fileURLToPath(new URL("../src", import.meta.url));
const skip = join(root, "components", "marketing");
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (p === skip) continue;
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(jsx?|css)$/.test(name)) files.push(p);
  }
})(root);

const typo = /\b(?:bg|text|border|ring|from|to|via|fill|stroke|outline|divide|placeholder)-[a-z]+(?:-[a-z]+)*0\b/g;
const removed = new RegExp(`(?<=[a-z])-(?:${REMOVED.join("|")})(?![\\w-])`, "g");
const errors = [];
let hex = 0, px = 0;
for (const f of files) {
  const raw = readFileSync(f, "utf8");
  if (raw.includes("design-check: allow-file")) continue;
  const src = raw.split("\n").filter((l) => !l.includes("design-check: allow")).join("\n");
  const rel = relative(root, f).split(sep).join("/");
  hex += (src.match(/#[0-9a-fA-F]{3,8}\b/g) || []).length;
  px += (src.match(/text-\[[0-9.]+px\]/g) || []).length;
  for (const m of src.match(typo) || []) errors.push(`${rel}: typo class "${m}"`);
  for (const m of src.match(removed) || []) errors.push(`${rel}: removed token "${m.slice(1)}"`);
}
if (hex > BASELINE.hex) errors.push(`hex literals ${hex} > baseline ${BASELINE.hex}: use a token`);
if (px > BASELINE.px) errors.push(`text-[Npx] sizes ${px} > baseline ${BASELINE.px}: use the type scale`);
console.log(`check:design  files ${files.length}  hex ${hex}/${BASELINE.hex}  text-[px] ${px}/${BASELINE.px}`);
if (errors.length) { console.error(errors.join("\n")); process.exit(1); }
