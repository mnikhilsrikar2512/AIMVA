import { useEffect, useRef, useState } from "react";
import { tr } from "../lib/i18n";
import { motion } from "framer-motion";
import { rise, stagger } from "./Motion";
import { Link } from "react-router-dom";
import {
  AudioLines, CalendarClock, Check, ChevronDown, ChevronUp, Copy, FileText, Flag, IndianRupee, Languages, Mail, Megaphone,
  CalendarDays, MessageCircle, Phone, PhoneCall, RefreshCw, Send, ShieldCheck, StickyNote, UserPlus, X,
} from "lucide-react";
import { toast } from "sonner";
import { Button, Chip, Spinner, cx } from "./ui";
import { BookDialog } from "./Booking";
import { del, get, patch, post } from "../lib/api";
import { parseServerDate, timeAgo } from "../lib/hooks";
import { useLeadEvents } from "../lib/live";
import { useIsClient } from "../lib/auth";
import { FollowUps } from "./Agents";
import { CallNotes } from "./CallNotes";
import { OpenQuestions } from "./OwnerAnswers";
import { AttachedFile, MessageText, SendExtras, addLine } from "./SendExtras";
import { useTranslations } from "../lib/translations";
import { LEAD_TONE, LOST_WHY, fromList } from "../lib/tone";
import { CloseLead, EditContact, FollowUpDay, dueToday } from "./LeadActions";

/** A lead's colour, its word and the reason. Nothing for lost, opted-out and test leads. */
export function LeadMark({ q, className }) {
  const t = LEAD_TONE[q?.colour];
  if (!t) return null;
  return (
    <span className={cx("inline-flex min-w-0 items-center gap-1.5 text-xs", className)}>
      <span aria-hidden className={cx("size-2 shrink-0 rounded-full transition-colors duration-500", t.dot)} />
      <span className="min-w-0 truncate"><span className="font-semibold text-strong">{tr(t.word)}</span><span className="text-muted"> · {tr(q.why)}</span></span>
    </span>
  );
}

const STAGES = ["new", "contacted", "qualified", "won", "lost"];
const STAGE_STYLE = {
  new: "border-brand bg-brand/15 text-brand",
  contacted: "border-brand/40 bg-brand/15 text-brand",
  qualified: "border-warm/40 bg-warm/15 text-warm",
  won: "border-success bg-success-soft text-success",
  lost: "border-danger/40 bg-danger/100/15 text-danger",
};
const SOURCE_TONE = { website: "brand", meta: "brand", google: "success", linkedin: "brand", whatsapp: "success", voice: "brand", manual: "neutral" };
const KIND = {
  created: { icon: UserPlus, color: "text-muted bg-surface-2/15" },
  form: { icon: FileText, color: "text-brand bg-brand/15" },
  ad: { icon: Megaphone, color: "text-brand bg-brand/15" },
  whatsapp: { icon: MessageCircle, color: "text-brand bg-brand/15" },
  call: { icon: AudioLines, color: "text-brand bg-brand/15" },
  stage: { icon: Flag, color: "text-warm bg-warm/15" },
  value: { icon: IndianRupee, color: "text-warm bg-warm/15" },
  note: { icon: StickyNote, color: "text-muted bg-surface-2/15" },
  question: { icon: MessageCircle, color: "text-warm bg-warm/15" },
  booking: { icon: CalendarDays, color: "text-brand bg-brand/15" },
  slots_offered: { icon: CalendarClock, color: "text-muted bg-surface-2/15" },
};
const FILTERS = [
  { value: "all", label: "All" },
  { value: "whatsapp", label: "WhatsApp" },
  { value: "call", label: "Calls" },
  { value: "form", label: "Forms & ads" },
  { value: "note", label: "Notes" },
];
// Drafts come from the server in the lead's own language; these only pick what the message is for.
const INTENTS = [
  { value: "auto", label: "Reply" },
  { value: "visit", label: "Ask for a visit", icon: CalendarClock },
  { value: "pricing", label: "Share pricing" },
  { value: "follow_up", label: "Follow up" },
];
const LANGUAGES = [
  ["en", "English"], ["hi-IN", "Hindi"], ["hi-Latn", "Hinglish"], ["bn-IN", "Bengali"], ["ta-IN", "Tamil"], ["te-IN", "Telugu"],
  ["gu-IN", "Gujarati"], ["kn-IN", "Kannada"], ["ml-IN", "Malayalam"], ["mr-IN", "Marathi"], ["pa-IN", "Punjabi"], ["od-IN", "Odia"], ["ur-IN", "Urdu"],
  ["te-Latn", "Telugu (English letters)"], ["ta-Latn", "Tamil (English letters)"],
];
const inAnotherDialog = (panel) => { const d = document.activeElement?.closest('[role="dialog"]'); return Boolean(d && panel && !d.contains(panel)); };
const typing = (el) => el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));

function CopyButton({ value }) {
  const [done, setDone] = useState(false);
  return (
    <button
      className="btn-subtle btn-sm h-7 px-2"
      aria-label="Copy"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setDone(true);
          setTimeout(() => setDone(false), 1200);
        } catch {
          toast.error("Couldn't copy");
        }
      }}
    >
      {done ? <Check className="size-3.5 text-brand" /> : <Copy className="size-3.5" />}
    </button>
  );
}

function waitedText(iso) {
  const t = timeAgo(iso);
  return t === "just now" ? "Waiting, just now" : `Waiting ${t.replace(" ago", "")}`;
}

function dayLabel(iso) {
  const d = parseServerDate(iso);
  const today = new Date();
  const yest = new Date(Date.now() - 86400000);
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === yest.toDateString()) return "Yesterday";
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

function TimelineItem({ item, onWhatsApp }) {
  const [open, setOpen] = useState(false);
  const k = KIND[item.kind] || KIND.note;
  const inbound = item.kind === "whatsapp" && item.meta.direction === "in";
  const transcript = item.meta?.transcript || [];
  const tr = useTranslations(transcript.filter((t) => t?.text).map((t) => t.text), open && !item.meta?.notes);
  return (
    <motion.li variants={rise} className="relative flex gap-3 pb-5 last:pb-0">
      <span className="absolute left-[15px] top-8 bottom-0 w-px bg-line" aria-hidden />
      <span className={cx("relative grid size-8 shrink-0 place-items-center rounded-full", k.color)}><k.icon className="size-4" /></span>
      <div className="min-w-0 flex-1 pt-1">
        <div className="flex items-baseline justify-between gap-2">
          <p className="text-sm font-medium text-strong">{item.title}</p>
          <span className="shrink-0 text-xs text-muted" title={parseServerDate(item.at).toLocaleString()}>{timeAgo(item.at)}</span>
        </div>
        {item.kind === "call" && (
          <div className="mt-1 flex flex-wrap gap-1.5">
            <LeadMark q={item.meta.mark} />
          </div>
        )}
        {item.kind === "call" && item.meta?.notes ? (
          <div className="mt-1.5 rounded-xl bg-ink/[0.03] px-3 py-2"><CallNotes notes={item.meta.notes} transcript={transcript} compact onWhatsApp={onWhatsApp} /></div>
        ) : item.body && (
          <div className={cx(
            "mt-1.5 whitespace-pre-wrap rounded-xl px-3 py-2 text-sm",
            item.kind === "whatsapp" ? (inbound ? "bg-surface-2 text-ink" : "bg-accent-soft text-brand") : "bg-ink/[0.03] text-muted"
          )}><MessageText>{item.body}</MessageText>{item.translation && <span className="mt-1 block border-t border-line/60 pt-1 text-xs text-muted">{item.translation}</span>}</div>
        )}
        {transcript.length > 0 && !item.meta?.notes && (
          <>
            <button className="mt-1.5 text-xs font-medium text-brand hover:underline" onClick={() => setOpen((o) => !o)}>
              {open ? "Hide transcript" : "Show transcript"}
            </button>
            {open && (
              <div className="mt-2 space-y-1 rounded-2xl bg-surface-2/60 p-3 text-xs">
                {transcript.map((t, i) => (
                  <p key={i}><b className={t.role === "agent" ? "text-brand" : "text-brand"}>{t.role === "agent" ? "Agent" : "Lead"}:</b> <span className="text-ink">{t.text}</span>
                    {tr[t.text] && <span className="block pl-4 text-muted">{tr[t.text]}</span>}</p>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </motion.li>
  );
}

// What the lead agreed to, when and where (kept for India's data protection law). Newest first.
function Consents({ rows }) {
  if (!rows?.length) return null;
  const latest = [...rows].reverse();
  return (
    <details className="group mt-3 text-xs">
      <summary className="cursor-pointer list-none text-muted hover:text-ink">
        <ShieldCheck className="mr-1 inline size-3.5 align-[-2px]" aria-hidden />What they agreed to
      </summary>
      <ul className="mt-2 space-y-2 border-l border-line pl-3">
        {latest.map((c) => (
          <li key={c.id}>
            <p className="text-ink"><b className={c.granted ? "text-strong" : "text-danger"}>{c.granted ? "Agreed" : "Withdrew"}</b>
              {" "}{c.purpose_label.toLowerCase()} · {c.source_label} · {dayLabel(c.at)} {parseServerDate(c.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</p>
            {c.notice && <p className="mt-0.5 text-muted">“{c.notice}”</p>}
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function LeadPanel({ leadId, onClose, onChanged, onDelete, startReply = false, ids = [], onNavigate }) {
  const [lead, setLead] = useState(null);
  const [bookOpen, setBookOpen] = useState(null);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState("all");
  const [composer, setComposer] = useState(null); // "whatsapp" | "note" | null
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState("");
  const [draft, setDraft] = useState(null);  // {text, language_name, intent, needs_template, template, note}
  const [intent, setIntent] = useState("auto");
  const isClient = useIsClient();  // view-only: no calls, messages, notes or edits
  const pos = ids.indexOf(leadId);
  const go = (step) => {
    const id = ids[pos + step];
    if (id && onNavigate) onNavigate(id, composer === "whatsapp");
  };

  const fetchDraft = async (want = "auto") => {
    setIntent(want);
    setBusy("draft");
    try {
      const d = await post(`/api/leads/${leadId}/reply-draft`, { intent: want });
      setDraft(d);
      setText(d.needs_template ? "" : d.text);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy("");
    }
  };
  const openWhatsApp = () => { setComposer("whatsapp"); setText(""); setDraft(null); fetchDraft("auto"); };
  const panelRef = useRef(null);
  const [closing, setClosing] = useState(null);  // "won" or "lost" while its question is open
  useLeadEvents((d) => { if (d.lead.id === leadId) load(); });

  const load = async (again = true) => {
    try {
      const l = await get(`/api/leads/${leadId}`);
      setLead(l);
      setError(null);
      // Customers' words in the owner's reading language are made in the background: look once more shortly.
      if (again && l.translating) setTimeout(() => load(false), 6000);
      return l;
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => {
    setLead(null);
    setComposer(null); setFile(null);
    setDraft(null);
    setFilter("all");
    let gone = false;
    // A question waiting for the owner has its own box; a drafted reply would only say "the team will confirm" again.
    load().then((l) => { if (!gone && startReply && !isClient && !l?.questions?.items?.length) openWhatsApp(); });
    const t = setInterval(load, 15000); // pick up new WhatsApp replies / call results
    return () => { gone = true; clearInterval(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [leadId]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.defaultPrevented || inAnotherDialog(panelRef.current)) return;  // a question opened from this panel has the keyboard
      if (e.key === "Escape") return onClose();
      if (typing(document.activeElement) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "j") { e.preventDefault(); go(1); }
      if (e.key === "k") { e.preventDefault(); go(-1); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  // Who opened the panel, read during the first render: the effect below moves focus into the panel first, so
  // reading it in the trap's effect got the panel itself and focus fell to the page body on close (WCAG 2.4.3).
  const openerRef = useRef(typeof document === "undefined" ? null : document.activeElement);
  useEffect(() => { if (!typing(document.activeElement)) panelRef.current?.focus(); }, [leadId]);
  // Keep Tab inside the panel while it is open, and give focus back to whatever opened it on close.
  useEffect(() => {
    const opener = openerRef.current;
    const trap = (e) => {
      const el = panelRef.current;
      if (e.key !== "Tab" || !el || inAnotherDialog(el)) return;
      const f = [...el.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),textarea:not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])')];
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (!el.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
      else if (e.shiftKey && (document.activeElement === first || document.activeElement === el)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", trap);
    return () => { document.removeEventListener("keydown", trap); if (opener instanceof HTMLElement && opener.isConnected) opener.focus(); };
  }, []);

  const act = async (key, fn, success) => {
    setBusy(key);
    try {
      const out = await fn();
      if (out?.timeline) setLead(out);
      else await load();
      onChanged?.();
      if (success) toast.success(typeof success === "function" ? success(out) : success);
      return true;
    } catch (e) {
      toast.error(e.message);
      return false;
    } finally {
      setBusy("");
    }
  };

  const firstName = (lead?.name || "there").split(" ")[0];
  const items = (lead?.timeline || []).filter((i) =>
    filter === "all" ? true : filter === "form" ? ["form", "ad", "created"].includes(i.kind) : filter === "note" ? ["note", "stage", "value"].includes(i.kind) : i.kind === filter
  );
  const groups = items.reduce((acc, i) => {
    const d = dayLabel(i.at);
    (acc[d] ||= []).push(i);
    return acc;
  }, {});

  const nextHint = ids[pos + 1] ? " Press J for the next lead." : "";
  // Without a connected business number (or outside the 24-hour window) the message goes from the owner's own WhatsApp.
  const ownAppFirst = composer === "whatsapp" && !!draft && (draft.needs_template || !draft.connected);
  const submitComposer = async (e) => {
    e.preventDefault();
    if (!text.trim() && !file) return;
    if (ownAppFirst) return sendFromOwnApp();
    const ok = composer === "whatsapp"
      ? await act("send", () => post(`/api/leads/${lead.id}/reply`, { text, intent, file_id: file?.id }), `Sent.${nextHint}`)
      : await act("note", () => post(`/api/leads/${lead.id}/notes`, { body: text }), "Note added");
    if (ok) { setText(""); setFile(null); setComposer(null); setDraft(null); }
  };
  // Opens the business's own WhatsApp with the draft filled in. Opened synchronously from the click so browsers
  // don't block it; AIMVA then records it on the lead (it can't see the message leave the phone).
  const sendFromOwnApp = async () => {
    const number = draft?.wa_number;
    const words = file ? addLine(text, file.text) : text;  // a wa.me link carries words only, so the file goes as its link
    if (!number || !words.trim()) return;
    window.open(`https://wa.me/${number}?text=${encodeURIComponent(words.trim())}`, "_blank", "noopener");
    const ok = await act("own", () => post(`/api/leads/${lead.id}/reply`, { text: words, intent, own_app: true }), `Opened in your WhatsApp and noted here.${nextHint}`);
    if (ok) { setText(""); setFile(null); setComposer(null); setDraft(null); }
  };
  const sendTemplate = async () => {
    const ok = await act("send", () => post(`/api/leads/${lead.id}/reply`, { template: true, intent }), `Approved template sent.${nextHint}`);
    if (ok) { setComposer(null); setDraft(null); }
  };
  const changeLanguage = async (code) => {
    const ok = await act("lang", () => patch(`/api/leads/${lead.id}`, { language: code }));
    if (ok && composer === "whatsapp") fetchDraft(intent);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Lead details">
      <div className="absolute inset-0 bg-strong/15" onClick={onClose} />
      <motion.aside
        ref={panelRef}
        tabIndex={-1}
        initial={{ x: "100%" }} animate={{ x: 0 }} transition={{ type: "spring", stiffness: 340, damping: 34 }}
        className="relative flex h-full w-full max-w-[480px] flex-col border-l border-line bg-surface shadow-xl outline-none"
      >
        {!lead ? (
          <div className="grid flex-1 place-items-center text-muted">{error ? <p className="text-sm">{error}</p> : <Spinner className="size-6" />}</div>
        ) : (
          <>
            {/* Header */}
            <div className="border-b border-line p-5">
              <div className="flex items-start gap-3">
                <div className="grid size-12 shrink-0 place-items-center rounded-full bg-surface-2 text-lg font-semibold text-strong ring-1 ring-line">
                  {(lead.name || lead.email || "#")[0].toUpperCase()}
                </div>
                <div className="min-w-0 flex-1">
                  <h2 className="truncate text-lg font-bold text-strong">{lead.name || lead.email || lead.phone}</h2>
                  <LeadMark q={lead.quality} className="mt-1 max-w-full [&>span:last-child]:whitespace-normal" />
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
                    <Chip tone={SOURCE_TONE[lead.source] || "neutral"}>{fromList(lead) ? tr("your list") : lead.source}</Chip>
                    {lead.opted_out && <Chip tone="danger">Opted out</Chip>}
                    {lead.is_test && <Chip tone="neutral">{tr("Test")}</Chip>}
                    {!isClient && (
                      <button type="button" disabled={busy === "test"} className="font-medium text-muted underline-offset-2 hover:text-strong hover:underline"
                        title={lead.is_test ? "Count this lead in your numbers again" : "Sent to check leads reach you: keep it, but never count it"}
                        onClick={() => act("test", () => patch(`/api/leads/${lead.id}`, { is_test: !lead.is_test }))}>
                        {tr(lead.is_test ? "Not a test" : "Mark as test")}
                      </button>
                    )}
                    {!isClient && ["orange", "yellow", "red"].includes(lead.quality?.colour) && (
                      <button type="button" disabled={busy === "fake"} className="font-medium text-muted underline-offset-2 hover:text-strong hover:underline"
                        title={lead.quality.colour === "red" ? "Put this lead back in your list" : "Leave this lead out of your numbers and stop automatic messages and calls"}
                        onClick={() => act("fake", () => patch(`/api/leads/${lead.id}`, { fake: lead.quality.colour !== "red" }))}>
                        {tr(lead.quality.colour === "red" ? "Not fake" : "Mark as fake")}
                      </button>
                    )}
                    {lead.needs_reply ? <span className="font-semibold text-warm">{dueToday(lead) ? tr("Follow up today") : waitedText(lead.waiting_since)}</span> : <span>{fromList(lead) ? tr("From your customer list") : <>Added {timeAgo(lead.created_at)}</>}</span>}
                    {isClient ? (lead.language_name && <span className="inline-flex items-center gap-1"><Languages className="size-3.5 text-muted" aria-hidden />{lead.language_name}</span>) : <label className="inline-flex items-center gap-1" title="The language replies are drafted in">
                      <Languages className="size-3.5 text-muted" aria-hidden />
                      <select aria-label="Language this lead writes in" className="cursor-pointer bg-transparent text-xs text-muted hover:text-ink"
                        value={lead.language || "en"} disabled={busy === "lang"} onChange={(e) => changeLanguage(e.target.value)}>
                        {LANGUAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
                      </select>
                    </label>}
                  </div>
                </div>
                <div className="-mr-2 -mt-1 flex items-center">
                  {ids.length > 1 && pos >= 0 && <>
                    <button className="btn-subtle btn-sm px-1.5" onClick={() => go(-1)} disabled={pos <= 0} aria-label="Previous lead (K)" title="Previous lead (K)"><ChevronUp className="size-4" /></button>
                    <button className="btn-subtle btn-sm px-1.5" onClick={() => go(1)} disabled={pos >= ids.length - 1} aria-label="Next lead (J)" title="Next lead (J)"><ChevronDown className="size-4" /></button>
                  </>}
                  <button className="btn-subtle btn-sm" onClick={onClose} aria-label="Close"><X className="size-4" /></button>
                </div>
              </div>

              {/* Contact */}
              <div className="mt-4 space-y-1.5 text-sm">
                {lead.phone && (
                  <div className="flex items-center gap-2"><Phone className="size-4 text-muted" /><a href={`tel:${lead.phone}`} className="flex-1 text-ink hover:text-strong">{lead.phone}</a><CopyButton value={lead.phone} /></div>
                )}
                {lead.email && (
                  <div className="flex items-center gap-2"><Mail className="size-4 text-muted" /><a href={`mailto:${lead.email}`} className="flex-1 truncate text-ink hover:text-strong">{lead.email}</a><CopyButton value={lead.email} /></div>
                )}
                {!isClient && <EditContact key={lead.id} lead={lead} act={act} busy={busy === "contact"} />}
              </div>

              {!isClient && <OpenQuestions lead={lead} act={act} busy={busy} />}

              {/* Quick actions (the agency's team only: a client's view is read-only) */}
              {!isClient && <>
              {lead.opted_out && (
                <div className="mt-4 rounded-xl bg-danger/100/10 p-3 text-xs text-ink">
                  <p><span className="font-semibold">They asked not to be contacted.</span> AIMVA won't WhatsApp or call them, and their follow-ups are cancelled. If they reply START, messages resume by themselves.</p>
                  <button className="mt-1.5 font-semibold text-muted underline hover:text-ink" disabled={busy === "optin"}
                    onClick={() => window.confirm("Only resume if the customer asked you to contact them again. Resume messages and calls?")
                      && act("optin", () => del(`/api/leads/${lead.id}/opt-out`), "Messages and calls resumed.")}>
                    They asked to hear from us again
                  </button>
                </div>
              )}
              <div className="mt-4 grid grid-cols-3 gap-2">
                <Button variant="ghost" size="sm" className="h-10" disabled={!lead.phone || lead.opted_out} busy={busy === "call"}
                  title={lead.phone ? "Have your AI voice agent call this lead (calls go out 9 am to 9 pm their time)" : "No phone number"}
                  onClick={() => act("call", () => post(`/api/leads/${lead.id}/call`, {}), (out) => out?.call_note || "AI agent is calling…")}>
                  <PhoneCall className="size-4" /> AI call
                </Button>
                <Button variant={composer === "whatsapp" ? "primary" : "ghost"} size="sm" className="h-10" disabled={!lead.phone || lead.opted_out}
                  onClick={() => (composer === "whatsapp" ? (setComposer(null), setDraft(null)) : openWhatsApp())}>
                  <MessageCircle className="size-4" /> WhatsApp
                </Button>
                <Button variant={composer === "note" ? "primary" : "ghost"} size="sm" className="h-10"
                  onClick={() => { setComposer(composer === "note" ? null : "note"); setText(""); }}>
                  <StickyNote className="size-4" /> Note
                </Button>
              </div>
              {!isClient && lead.phone && !lead.opted_out && !lead.last_out_at && ["drafted", "failed"].includes(lead.welcome?.status) && composer !== "whatsapp" && (
                <div className="mt-3 rounded-xl bg-warm-soft px-3 py-2.5 text-xs text-ink">
                  <p><span className="font-semibold">{(lead.name || "This lead").split(" ")[0]} hasn't heard from you yet.</span> Welcome messages
                    don't go out by themselves until your WhatsApp number is connected. For now, send it from your own WhatsApp.</p>
                  <Button size="sm" className="mt-2" onClick={openWhatsApp}><MessageCircle className="size-3.5" /> Send from my WhatsApp</Button>
                </div>
              )}
              <div className="mt-2 flex items-center gap-2 text-sm">
                <CalendarDays className="size-4 text-muted" aria-hidden />
                {lead.booking ? <>
                  <span className="flex-1 text-ink">{lead.booking.kind === "callback" ? "Call back" : "Booked"} <b className="text-strong">{lead.booking.label}</b></span>
                  <button className="text-xs text-muted underline hover:text-ink" onClick={() => setBookOpen("move")}>Move</button>
                </> : <button className="flex-1 text-left text-muted hover:text-ink" onClick={() => setBookOpen("new")}>Book a time</button>}
              </div>
              <BookDialog open={Boolean(bookOpen)} onClose={() => setBookOpen(null)} lead={bookOpen === "new" ? lead : null}
                booking={bookOpen === "move" ? lead.booking : null}
                onDone={(out) => { load(); onChanged?.(); toast.success(out.told === "sent" ? "Booked and confirmed on WhatsApp" : out.told === "drafted" ? "Booked. The confirmation is ready to send below." : "Booked"); }} />
              {!lead.opted_out && <FollowUpDay key={lead.id} lead={lead} act={act} busy={busy === "remind"} />}
              {lead.phone && !lead.opted_out && (
                <button className="mt-2 text-xs text-muted underline hover:text-ink" disabled={busy === "optout"}
                  onClick={() => window.confirm("Stop all WhatsApp messages and calls to this person?")
                    && act("optout", () => post(`/api/leads/${lead.id}/opt-out`, {}), "They won't be messaged or called again.")}>
                  Stop messaging this person
                </button>
              )}
              </>}
              <div className="mt-3"><FollowUps key={lead.id} leadId={lead.id} /></div>
              <Consents rows={lead.consents} />

              {composer === "whatsapp" && draft?.needs_template && (
                <div className="mt-3 space-y-2 rounded-xl bg-warm-soft px-3 py-2.5 text-sm text-ink">
                  <p>{draft.note}</p>
                  <div className="flex flex-wrap items-center gap-2">
                    {draft.template
                      ? <Button size="sm" busy={busy === "send"} onClick={sendTemplate}><Send className="size-3.5" /> Send approved template</Button>
                      : <Link to="/app/whatsapp?templates=1" className="btn-ghost btn-sm">Add your template</Link>}
                  </div>
                </div>
              )}
              {composer && !isClient && (
                <form onSubmit={submitComposer} className="mt-3 space-y-2">
                  {composer === "whatsapp" && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      {INTENTS.map((q) => (
                        <button type="button" key={q.value} onClick={() => fetchDraft(q.value)} disabled={busy === "draft"}
                          className={cx("chip cursor-pointer", intent === q.value ? "border-line-strong text-strong" : "border-line text-muted hover:text-ink")}>{q.label}</button>
                      ))}
                      {busy === "draft" && <Spinner className="size-3.5" />}
                    </div>
                  )}
                  <textarea className="input" rows={3} autoFocus value={text} onChange={(e) => setText(e.target.value)}
                    placeholder={composer === "whatsapp" ? `Message ${firstName} on WhatsApp…` : "Add a private note…"}
                    onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submitComposer(e); }} />
                  {composer === "whatsapp" && <AttachedFile file={file} onRemove={() => setFile(null)} />}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-2 whitespace-nowrap text-xs text-muted">
                      {composer === "whatsapp" && <SendExtras onText={(x) => setText((v) => addLine(v, x))} onFile={setFile} />}
                      {composer === "whatsapp" && draft && <>
                        <span>In {draft.language_name}</span>
                        <button type="button" className="inline-flex items-center gap-1 text-brand hover:underline" onClick={() => fetchDraft(draft.by === "missed_call" ? "follow_up" : intent)} disabled={busy === "draft"}>
                          <RefreshCw className="size-3" /> Redraft
                        </button>
                      </>}
                      {composer !== "whatsapp" && "⌘/Ctrl + Enter to send"}
                    </span>
                    {ownAppFirst ? (
                      <Button type="button" size="sm" busy={busy === "own"} disabled={!text.trim() && !file} onClick={sendFromOwnApp}
                        title="Opens WhatsApp on this device with the message filled in. You press send.">
                        <MessageCircle className="size-3.5" /> Send from my WhatsApp
                      </Button>
                    ) : (
                      <span className="flex items-center gap-1">
                        {composer === "whatsapp" && draft?.wa_number && (
                          <Button type="button" size="sm" variant="ghost" busy={busy === "own"} disabled={!text.trim() && !file} onClick={sendFromOwnApp}
                            title="Send from your own WhatsApp instead"><Phone className="size-3.5" /><span className="sr-only">Send from my WhatsApp</span></Button>
                        )}
                        <Button type="submit" size="sm" busy={busy === "send" || busy === "note"} disabled={!text.trim() && !(file && composer === "whatsapp")}>
                          <Send className="size-3.5" /> {composer === "whatsapp" ? "Send" : "Save note"}
                        </Button>
                      </span>
                    )}
                  </div>
                </form>
              )}

              {/* Stage + value */}
              {isClient ? (
                <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-muted">
                  <span className="inline-flex items-center gap-1.5">Stage <span className={cx("chip px-3 py-1 capitalize", STAGE_STYLE[lead.stage])}>{lead.stage}</span></span>
                  <span>Deal value <span className="font-medium text-strong">{lead.value ? `₹${Number(lead.value).toLocaleString("en-IN")}` : "not set"}</span></span>
                </div>
              ) : <>
              <div className="mt-4">
                <p className="label">Stage</p>
                <div className="flex flex-wrap gap-1.5">
                  {STAGES.map((s) => (
                    <button key={s} disabled={busy === "stage"}
                      onClick={() => s !== lead.stage && (s === "won" || s === "lost") ? setClosing(s) : s !== lead.stage && act("stage", () => patch(`/api/leads/${lead.id}`, { stage: s }), `Moved to ${s}`)}
                      className={cx("chip cursor-pointer px-3 py-1 capitalize transition", s === lead.stage ? STAGE_STYLE[s] : "border-line text-muted hover:border-line-strong hover:text-ink")}>
                      {s === lead.stage && <Check className="size-3" />}{s}
                    </button>
                  ))}
                </div>
                {lead.stage === "lost" && lead.lost_reason && <p className="mt-1.5 text-xs text-muted">{tr(LOST_WHY[lead.lost_reason])}</p>}
              </div>
              {closing && <CloseLead lead={lead} stage={closing} onClose={() => setClosing(null)}
                onDone={(body) => closing === "again" ? act("sale", () => post(`/api/leads/${lead.id}/sales`, body), tr("Sale added"))
                  : act("stage", () => patch(`/api/leads/${lead.id}`, body), `Moved to ${closing}`)} />}
              <label className="mt-3 flex items-center gap-2 text-sm text-muted">
                Deal value
                <input type="number" min="0" className="input h-8 w-36 text-xs" defaultValue={lead.value || ""} placeholder="0" key={lead.value}
                  onBlur={(e) => {
                    const v = Number(e.target.value) || 0;
                    if (v !== lead.value) act("value", () => patch(`/api/leads/${lead.id}`, { value: v }), "Value updated");
                  }} />
              </label>
              {lead.stage === "won" && (
                <div className="mt-2 text-sm">
                  {lead.sales.length > 1 && (
                    <ul className="mb-1.5 space-y-1">
                      {lead.sales.filter((s) => s.amount > 0).map((s, i, all) => (
                        <li key={s.at} className="flex items-center gap-3 text-ink">
                          <span className="font-medium tabular-nums text-strong">₹{Number(s.amount).toLocaleString("en-IN")}</span>
                          <span className="text-muted">{new Date(s.at).getFullYear() > 2000 ? parseServerDate(s.at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : ""}</span>
                          {i === all.length - 1 && <button type="button" disabled={busy === "sale"} className="text-xs text-muted underline hover:text-ink" onClick={() => act("sale", () => del(`/api/leads/${lead.id}/sales/last`), tr("Sale removed"))}>{tr("Remove")}</button>}
                        </li>
                      ))}
                    </ul>
                  )}
                  <button type="button" className="min-h-9 font-medium text-brand hover:underline" onClick={() => setClosing("again")}>{tr("They bought again")}</button>
                </div>
              )}
              {onDelete && <button type="button" onClick={() => onDelete(lead)} className="mt-3 block text-xs text-muted underline-offset-2 hover:text-danger hover:underline">Delete this lead</button>}
              </>}
            </div>

            {/* Timeline */}
            <div className="flex items-center gap-1.5 overflow-x-auto border-b border-line px-5 py-3">
              {FILTERS.map((f) => (
                <button key={f.value} onClick={() => setFilter(f.value)}
                  className={cx("whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-medium transition", filter === f.value ? "bg-ink/[0.06] text-strong" : "text-muted hover:text-ink")}>
                  {f.label}
                </button>
              ))}
            </div>
            <div className="flex-1 overflow-y-auto p-5">
              {items.length === 0 ? (
                <p className="py-10 text-center text-sm text-muted">Nothing here yet.</p>
              ) : Object.entries(groups).map(([day, list]) => (
                <section key={day} className="mb-6 last:mb-0">
                  <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">{day}</p>
                  <motion.ol variants={stagger} initial="hidden" animate="show">{list.map((i) => <TimelineItem key={i.id} item={i} onWhatsApp={isClient || !lead.phone || lead.opted_out ? undefined : openWhatsApp} />)}</motion.ol>
                </section>
              ))}
            </div>
            {!isClient && <div className="border-t border-line px-5 py-3 text-xs text-muted">
              Need a full chat? <Link to="/app/whatsapp" className="text-brand hover:underline">Open WhatsApp inbox</Link>
            </div>}
          </>
        )}
      </motion.aside>
    </div>
  );
}
