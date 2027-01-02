// Leads report: who asked, where from, who to call first, then everyone (respecting the filters on screen).
import { cap, createReport, dateTime, day, inr, num, pct } from "./kit";
import { parseServerDate } from "../hooks";
import { LEAD_TONE } from "../tone";

const STAGES = ["new", "contacted", "qualified", "won", "lost"];
const STAGE_COLOR = { new: [15, 40, 47], contacted: [0, 105, 107], qualified: [161, 92, 0], won: [0, 163, 164], lost: [169, 184, 187] };

export async function leadsReport({ leads, business, filters = {}, filename }) {
  const filtered = Object.entries(filters).filter(([, v]) => v);
  const period = filtered.length
    ? `Filtered: ${filtered.map(([k, v]) => (k === "q" ? `“${v}”` : `${k} ${v}`)).join(", ")} · as of ${day(new Date())}`
    : `All leads as of ${day(new Date())}`;
  const r = await createReport({ title: "Leads report", business, period });
  r.header();

  const total = leads.length;
  const word = (l) => LEAD_TONE[l.quality?.colour]?.word || "—";
  const keen = leads.filter((l) => ["green", "yellow"].includes(l.quality?.colour));
  const ready = keen.filter((l) => l.quality.colour === "green").length;
  const keenWaiting = keen.filter((l) => l.needs_reply).sort((a, b) => (a.quality.colour === "green" ? 0 : 1) - (b.quality.colour === "green" ? 0 : 1)
    || new Date(a.waiting_since) - new Date(b.waiting_since));
  const won = leads.filter((l) => l.stage === "won");
  const wonValue = won.reduce((s, l) => s + (l.value || 0), 0);
  const bySource = Object.entries(leads.reduce((m, l) => ({ ...m, [l.source]: (m[l.source] || 0) + 1 }), {})).sort((a, b) => b[1] - a[1]);
  const now = Date.now(), wk = 7 * 86400000;
  const at = (l) => parseServerDate(l.created_at).getTime();
  const thisWeek = leads.filter((l) => now - at(l) < wk).length, lastWeek = leads.filter((l) => now - at(l) >= wk && now - at(l) < 2 * wk).length;

  r.kpis([
    { label: "Leads", value: num(total), note: thisWeek || lastWeek ? `${thisWeek} in the last 7 days` : null },
    { label: LEAD_TONE.green.word, value: num(ready) },
    { label: LEAD_TONE.yellow.word, value: num(keen.length - ready) },
    { label: "Won", value: num(won.length), note: wonValue ? `${inr(wonValue)} in deals` : null, tone: "good" },
  ]);

  r.section("At a glance");
  const top = bySource[0];
  const stale = leads.filter((l) => l.stage === "new" && now - at(l) > 2 * 86400000).length;
  r.takeaways([
    top && total ? `${cap(top[0])} brought the most leads: ${top[1]} of ${total} (${pct(top[1], total)}%).` : "",
    keenWaiting.length ? `${keenWaiting.length} ready or interested lead${keenWaiting.length === 1 ? " is" : "s are"} waiting for you. Call them first: they are listed below.` : "",
    stale ? `${stale} lead${stale === 1 ? " has" : "s have"} been marked new for more than 2 days.` : "",
    thisWeek !== lastWeek && (thisWeek || lastWeek) ? `${thisWeek} lead${thisWeek === 1 ? "" : "s"} came in the last 7 days, ${thisWeek > lastWeek ? "up" : "down"} from ${lastWeek} the week before.` : "",
    won.length ? `${won.length} won (${pct(won.length, total)}% of leads)${wonValue ? `, worth ${inr(wonValue)}` : ""}.` : "",
  ]);

  r.section("Where they are and where they came from");
  r.barsPair(
    { title: "By stage", items: STAGES.map((s) => ({ label: cap(s), value: leads.filter((l) => l.stage === s).length, color: STAGE_COLOR[s] })) },
    { title: "By source", items: bySource.slice(0, 6).map(([s, n]) => ({ label: cap(s), value: n })) },
  );

  r.section("Call these first", keenWaiting.length ? "Ready and interested leads who are waiting for you, readiest first." : null);
  r.table({
    columns: [{ label: "Name" }, { label: "Phone" }, { label: "Source" }, { label: "How ready" }, { label: "Stage" }, { label: "Arrived" }],
    rows: keenWaiting.map((l) => [l.name || l.email || "—", l.phone || "—", l.source === "import" ? "Your list" : cap(l.source), word(l), cap(l.stage), l.source === "import" ? "" : dateTime(l.created_at)]),
    empty: keen.length ? "Nobody ready or interested is waiting. Nice work." : "No ready or interested leads yet.",
  });

  r.section(`All leads (${total})`, filtered.length ? "Only the leads that match the filters on screen." : "Newest first.");
  r.table({
    columns: [{ label: "Name" }, { label: "Phone" }, { label: "Source" }, { label: "How ready" }, { label: "Stage" }, { label: "Arrived" }],
    rows: [...leads].sort((a, b) => at(b) - at(a)).map((l) => [l.name || l.email || "—", l.phone || l.email || "—", l.source === "import" ? "Your list" : cap(l.source), word(l), cap(l.stage), l.source === "import" ? "" : dateTime(l.created_at)]),
  });
  r.save(filename);
}
