# Design System Audit — AIMVA

Audited 2026-12-02 against `frontend/src` (84 JSX files, ~13k lines in the main screens), `index.css`, `design.md`, and the backend output pipeline (`site_showcase.py`, `routers/sites.py`, `design_intel/`, `brand.py`, `quality.py`). Counts come from grep over the source and exclude `lib/reports` unless noted.

## Summary

**Components reviewed:** 14 shared primitives in `components/ui.jsx` + 6 shadcn wrappers | **Issues found:** 23 | **Score:** 64/100

The base is good: one token file, a `Button` with busy/slow/double-click guard, Radix-backed `Modal` and `Tabs`, an `Empty` pattern, a contrast-checked palette and a backend that audits generated pages (`quality.design_checks`). What drags the score down is **drift**: the rule book, the tokens and the screens describe three different brands, legacy names hide broken classes, and generated outputs (pages, ads) use two separate token systems that the Brand kit only half drives.

| Area | Score | Note |
|---|---|---|
| Tokens defined | 8/10 | Clean `@theme`, contrast ratios documented. Duplicates and legacy aliases. |
| Token adoption | 5/10 | 374 hex literals, 226 arbitrary font sizes, 194 arbitrary colours, 123 inline styles. |
| Components | 7/10 | Good primitives, well used (`Button` 162, `Field` 135). 190 of 245 raw `<button>` bypass them. |
| Docs | 5/10 | `design.md` is strong on behaviour, but its colour section is out of date and no component docs exist. |
| Output consistency | 5/10 | Two page renderers with separate palettes/fonts/radii; ad renderer has no Indian-script font. |

---

## 1. Bugs found (fix first, they render wrong today)

| # | Bug | Where | Fix |
|---|---|---|---|
| B1 | **Invalid Tailwind classes** from an old find-and-replace: `bg-lavender0` (20×) and `bg-warm-soft0` (7×). They generate no CSS, so status dots show no colour. | `ui.jsx` `TONES`, `LeadPanel` (10), `Agents` (7), `Command`, `ForYou`, `Quality`, `Analytics` | Replace with `bg-brand` and `bg-warm`. Add a lint/grep check in CI for `[a-z]0\b` class suffixes. |
| B2 | **No success colour.** `tone="green"` maps to brand teal, so "Live", "Won", "Paid" look the same as a link. Screens patched it with raw `emerald-*` (11×). | `TONES.green`, raw palette uses | Add `--color-success` (e.g. `#067647`, 5.9:1) + `--color-success-soft`, map `green` to it, remove raw emerald. |
| B3 | **Text under the 12px floor** design.md sets: `text-[11px]` 21× plus `font-size:11px` in generated pages. | App screens, `site_showcase.py` | Raise to 12px (`text-xs`). `quality.small_text` already flags this in pages, so the showcase template fails its own check. |
| B4 | **Ad renderer can't draw Indian scripts.** `brand.render_ad` loads only `Inter.ttf`; Telugu/Hindi headlines become boxes. `text_layers.py` already uses the bundled Noto fonts. | `backend/app/brand.py:184` | Reuse the script-detect + Noto fallback from `text_layers.py` in `_font`. |
| B5 | **Legacy violet fallback.** `brand._hex` falls back to `(109, 93, 252)` (old purple brand) when a kit colour is missing. | `brand.py:207` | Fall back to the workspace's primary, else Storm Green `#0f282f`. |
| B6 | `HEAD_FONTS["jakarta"]` in the showcase renders **Playfair Display**, not Jakarta. Owners picking "Jakarta" get a serif. | `site_showcase.py:30` | Point it at Plus Jakarta Sans, same as `routers/sites.py FONTS`. |

## 2. Naming consistency

| Issue | Components / tokens | Recommendation |
|---|---|---|
| Tone names describe colours that no longer exist: `violet`, `pink`, `blue`, `cyan`, `green` all render brand teal. | `TONES`, `PageHeader`, `Stat`, `Chip`, `Notice` (53 call sites) | Rename to semantic tones: `brand`, `neutral`, `success`, `attention`, `danger`. Keep old keys as aliases for one release, then remove. |
| Token aliases kept "so classes follow": `peach` = cyan, `lavender` = cyan tint, `brand-2` = `brand`, `faint` = `muted`, `accent-on-dark` = `brand-on-dark`. | `index.css @theme` | Collapse to one name each. Codemod the classes (`bg-lavender` → `bg-accent-soft`, `text-faint` → `text-muted`). |
| Comments reference old concepts ("the screen's one **rani** element", "terracotta", "warm paper"). | `index.css`, `design.md §2, §9, §9b` | Update `design.md` colour/type language to the current Storm Green + Vivid Cyan system (see §6). |
| Radius scale is muddled: `xl` = `lg` = 8px, `2xl` = `3xl` = 10px, `md` = 6px. Screens use all of them (71 `xl`, 71 `2xl`, 43 `lg`, 48 bare `rounded`). | `@theme` radius overrides | Three named radii: `--radius-control` 6px, `--radius-card` 10px, `full`. Map the rest. |
| Two dialog and two tab systems exposed: `ui.Modal`/`ui.Tabs` wrap shadcn, but 4 files import `shadcn/dialog` and 2 import `shadcn/tabs` directly. | `components/shadcn/*` | Make `ui.jsx` the only public entry. Lint-ban direct `shadcn/` imports outside `ui.jsx`. |
| Local one-off primitives: `Toggle` in `BrandControls.jsx`, `Pill` in `Start.jsx`. | — | Promote to `ui.Switch` and `ui.Segmented`. |

## 3. Token coverage

| Category | Defined | Hardcoded values found |
|---|---|---|
| Colours | 26 tokens (≈14 unique) | **374** hex literals in JSX (77 in `AdPlacements`, 33 `VisualEditor`, 13 `Analytics`; ~150 in marketing 3D scenes, acceptable), **194** `bg-[#…]`-style arbitrary colours, 79 `rgba()`, 26 raw Tailwind palette colours |
| Typography | 4 families, Tailwind default scale | **226** arbitrary sizes: `13px` 57×, `15px` 52×, `11px` 21×, `12px` 20×, `30px` 10×, `40px` 7×. No line-height or tracking tokens. |
| Spacing | Tailwind default 4px scale | **217** arbitrary spacing/size values (`p-[…]`, `w-[…]`, `max-w-[…]`) |
| Radius | 3 overrides (overlapping) | 6 radius sizes in use plus `rounded-[…]` |
| Shadows | `soft`, `lift` | 37 bare `shadow`, plus `shadow-sm/md/lg/xl/2xl` and 8 arbitrary shadows, including an **amber glow** `rgba(244,162,28,.75)` from an older brand. design.md says "no floating shadows". |
| Motion | 9 keyframes, reduced-motion rule | Durations are hand-written per component; no `--duration-*` / `--ease-*` tokens. framer-motion values not shared. |
| Charts | none | `Analytics.jsx` hardcodes 13 hexes; PDF kit has its own palette. No shared chart palette. |

**Type scale to adopt** (absorbs the 13/15/30/40 arbitrary sizes): `--text-caption 12px`, `--text-body-sm 13px`, `--text-body 14px`, `--text-body-lg 15px`, `--text-title 18px`, `--text-h2 22px`, `--text-h1 30px`, `--text-display 40px`. Each with a paired line height.

## 4. Component completeness

| Component | States | Variants | A11y | Docs | Score |
|---|---|---|---|---|---|
| `Button` | ✅ busy, slow ("Still working…"), disabled, double-click guard | ⚠️ primary/accent/ghost/subtle/danger, but only `sm` size; `btn-accent` used once in the whole app | ✅ `aria-busy` | ⚠️ inline comments | 8/10 |
| `IconButton` | ✅ busy, danger | ⚠️ one size | ✅ required label + tooltip | ⚠️ | 8/10 |
| `Field` / `.input` | ⚠️ no error/invalid state, no `aria-describedby` wiring for hint | ⚠️ no sizes | ⚠️ label not linked by `htmlFor` automatically | ❌ | 5/10 |
| `Modal` | ✅ Radix focus trap, Esc | ✅ 3 widths | ✅ | ⚠️ | 8/10 |
| `Tabs` (segmented) | ✅ | ⚠️ one style | ✅ arrow keys | ❌ | 7/10 |
| `Chip` | ⚠️ static only | ❌ tones broken (B1/B2) | ⚠️ colour-only meaning | ❌ | 4/10 |
| `Notice` | ⚠️ no dismiss | ❌ same tone problem | ⚠️ no `role="status"` | ❌ | 5/10 |
| `Empty` | ✅ big / compact / filtered | ✅ | ✅ | ✅ JSDoc | 9/10 |
| `ListSkeleton` / `JobProgress` | ✅ | ✅ | ⚠️ no `aria-live` on progress text | ⚠️ | 7/10 |
| `Stat` / `StatStrip` | ✅ | ⚠️ tone names | ✅ | ❌ | 6/10 |
| `PageHeader` | ✅ | ⚠️ hardcoded `text-[30px]`, `text-[15px]` | ✅ | ❌ | 6/10 |
| `Card` | ✅ phone band behaviour | ⚠️ `card-pad` used 3× vs `card` 56× (padding done by hand) | n/a | ❌ | 6/10 |
| Missing | — | `Switch`, `Segmented`/`Pill`, `Select`, `Checkbox`, `Badge`/status dot, `Toast` wrapper over sonner, `Table` (`.table-stack` is CSS only) | — | — | — |

Adoption: 190 of 245 `<button>` elements are raw (not `Button`/`.btn*`). Many are legitimate (rail, rows, menu items), but each re-implements hover/focus/disabled. 182 of 235 form controls use `.input`.

## 5. Generated outputs (pages, ads, PDFs) — the user-facing system

This is the part owners actually ship, so it matters more than the app chrome.

| Finding | Evidence | Effect on users |
|---|---|---|
| **Two page renderers, two token systems.** `template_html` uses `LOOKS` (radius/shadow/weight), `FONTS`, `on_color()` and design_intel. `showcase_html` uses its own `PALETTES` (6 dark+gold luxury palettes), `HEAD_FONTS`, `--dk/--gd/--lt`, and ignores the matched body font. | `routers/sites.py:66-80`, `site_showcase.py:20-34, 301` | A dentist and a gym on "Showcase" both get a dark-and-gold luxury page. Brand kit colours apply only when `palette == "brand"`. |
| **Hash-picked palette.** Showcase with `palette="auto"` picks by `crc32(business name) % 6`, not by industry. | `site_showcase.palette_for` | Look is random relative to the business; design_intel's industry match is skipped for this layout. |
| **Brand colours aren't contrast-fixed before use** in Showcase; the template path uses `on_color()`. | `palette_for` returns raw `b.primary, b.accent` | Light brand colours give unreadable gold-on-white text; caught only after render by `quality.button_contrast`. |
| **Hardcoded neutrals** (`#1f2328`, `#5d6470`, `#fff`, `rgba(20,20,20,.1)`) and fixed px sizes in generated CSS. | `site_showcase.py:301-348` | Can't theme dark/light or respect a brand's neutral. |
| **No Indian-script fonts in generated pages.** Pages load Inter/Jakarta/Playfair only; the app itself ships 9 Noto families. | 0 `Noto` in `sites.py`/`site_showcase.py` | Telugu/Hindi copy falls back to device fonts: inconsistent weight and line height, and Playfair headings sit next to system Devanagari. |
| **Generation sizes ≠ export sizes.** Images generate at `896×1120` (4:5) and `768×1344` (9:16), exported as `1080×1350` / `1080×1920`. | `content.py:56` vs `content.py:968` | Every 4:5 and 9:16 ad is upscaled ~1.2–1.4×, softening text and logos. |
| **Ad text layer** has no safe zones per placement (Reels/Stories UI covers top ~14% and bottom ~20%). | `brand.render_ad` | Headlines and CTAs land under Instagram's UI on 9:16. |
| **PDF reports** use their own colours (design.md still says "terracotta accents"). | `lib/reports/kit.js` | Reports don't match the app or the brand kit. |
| ✅ Good: `quality.design_checks` (contrast, input size, labels, motion, lazy images, focus, small text, emoji) + `page_score.improve` loop + `fixer` agent. | `quality.py:377` | Strong base to extend into a full output gate (see §7). |

---

## 6. Priority fix list

Ordered by user impact ÷ effort. P0 = this week, P1 = next 2 weeks, P2 = this quarter.

### P0 — broken or wrong today
1. **Fix invalid tone classes** (B1) and **add a success colour** (B2). ~1 hour. Status dots show colour again. `ui.jsx` + grep-replace across 27 sites in 7 files.
2. **Ad renderer Noto fallback** (B4) and **remove violet fallback** (B5). ~2 hours. Regional-language ads stop shipping with boxes. Reuse `text_layers.py`'s font picker.
3. **Generate at export size** for 4:5 and 9:16 (or upscale with a proper model before the text layer is drawn), and **add placement safe zones** to `render_ad`. ~half day. Sharper ads, CTAs not hidden under Reels UI.
4. **Showcase: raise 11px text to 12px, fix `jakarta` font mapping, run brand colours through `on_color()`/contrast fix before render** (B3, B6). ~2 hours. Stops the showcase failing its own quality checks.

### P1 — consolidate the system
5. **Rewrite `design.md` §2 colour/type rules** to the current Storm Green + Vivid Cyan system; drop terracotta/warm-paper/"rani". Single source of truth again. ~1 hour.
6. **Collapse token aliases and rename tones** to `brand / neutral / success / attention / danger`; three radii; type scale from §3. Codemod classes, keep aliases one release. ~1 day.
7. **Replace the 226 arbitrary font sizes and top hex offenders** (`AdPlacements`, `VisualEditor`, `Analytics`, `ImageEditor`, `Auth`) with tokens. Add a chart palette token set shared by Recharts and the PDF kit. ~1–2 days.
8. **Add missing primitives**: `Switch`, `Segmented`, `Select`, `Checkbox`, `Badge`, `Toast` wrapper; `Field` gets `error` + `aria-describedby` + auto `htmlFor`. Ban direct `shadcn/` imports outside `ui.jsx`. ~2 days.
9. **Guardrail in CI**: a 30-line script that fails the build on new `#hex` in app JSX (allow-list marketing 3D files), `text-[Npx]`, raw palette colours, and the `*0` class typo. Prevents drift coming back. ~2 hours.

### P2 — scale the output system (see §7)
10. One **output token schema** feeding every renderer.
11. **Industry-aware look presets** replacing the hash palette.
12. **Output quality gate** extended to ads and PDFs.
13. **Component docs page** (one route in the app, dev-only) showing every primitive, state and tone.

---

## 7. How to scale output quality for users

The app UI serves one team; the **outputs** (pages, ads, images, videos, PDFs) serve every business owner and every one of their customers. Scaling means: more businesses get on-brand, readable, conversion-ready outputs without anyone hand-tuning them. Five moves, in order.

### 7.1 One output token schema, every renderer reads it
Create `backend/app/output_tokens.py` that turns *Brand kit → design_intel match → defaults* (in that priority, matching the existing "owner's choice wins" rule) into one resolved object:

```
OutputTokens = {
  color: { primary, on_primary, accent, on_accent, ink, muted, line, surface, surface_alt },   # all contrast-checked
  font:  { heading, body, script_fallbacks[] },        # Noto families picked by detected copy script
  shape: { radius_control, radius_card, shadow },      # from LOOKS
  type:  { scale[], weight_heading },
  motion:{ allowed: bool }                             # respects reduced motion
}
```
`template_html`, `showcase_html`, `render_ad`, the PDF kit and the image prompt builder (`brand_prompt`) all consume it. Result: a brand change updates pages, ads, images and reports together, and fixes (like contrast) are made once.

### 7.2 Contrast and legibility are fixed *before* render, not reported after
Move the work of `quality.button_contrast` upstream: when resolving tokens, if `primary` on white is under 4.5:1, derive a darker text variant (`_shift` already exists) and keep the owner's exact hex for fills only. Same idea the app uses for Vivid Cyan vs Deep Cyan. Owners keep their colour; their customers can read it.

### 7.3 Industry-aware presets instead of random palettes
Replace `crc32 % 6` with design_intel's category match → a **look preset** (palette family + font pair + `LOOKS` key + section order from `landing.csv`). Keep the 6 luxury palettes as the "premium real estate / hospitality" family only. Add 4–6 families that fit the common Indian SMB verticals in `templates_catalog.py` (clinics, coaching/education, salons, restaurants, local services, retail). Store the chosen preset on the site so regenerating doesn't change the look.

### 7.4 Multi-script and multi-format by default
- Detect the copy's script and add the matching Noto family to the page's font link and to `render_ad`; set script-specific line height (Indic scripts need ~1.6–1.7).
- Make `AD_SIZES` the single size list; generate at those sizes; define per-placement **safe zones** and a text-length budget per size so one headline adapts (shorter on 9:16, full on 1.91:1).
- One "make all sizes" action that renders every placement from one brief using the same tokens, so a campaign set looks like a set.

### 7.5 A quality gate on every output, with auto-fix
Extend `quality.design_checks` + `page_score.improve` + `agents/fixer.py` (already a loop for pages) to:
- **Ads:** text contrast over the actual image region, text inside safe zone, logo present and not clipped, min text size per placement, script renders (no tofu: check glyph coverage with the chosen font).
- **Images:** resolution ≥ export size, faces/products not cropped by the target aspect.
- **PDFs:** brand colours used, ₹ renders.
Score each output 0–100, auto-fix what's fixable, and only show the owner the ones that need a decision. Log scores per industry so you can see which preset underperforms and tune it, which is how quality improves as user count grows rather than degrading.

### Measure it
Track per output: quality score at first render, % auto-fixed, % the owner edits before publishing, and (for pages/ads) lead conversion by preset. A preset with high edit rate or low conversion is the next one to redesign.

---

## Appendix: commands used
```
grep -rEo "#[0-9a-fA-F]{6}\b" frontend/src --include=*.jsx | grep -v lib/reports | wc -l    # 374 hex
grep -rEoh "text-\[[0-9.]+(px|rem)\]" frontend/src | sort | uniq -c                      # 226 arbitrary sizes
grep -rEoh "bg-(lavender0|warm-soft0)" frontend/src | sort | uniq -c                     # 27 broken classes
```
