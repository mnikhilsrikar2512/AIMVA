// Home's one box (plan S1, S2, S4; 2026-11-21): "What do you need today?" in the owner's language, four starters
// written from what the business is missing, and three plain choices when a sentence points nowhere. It never says how
// a sentence was read (quiet-intelligence rule); the screen it opens is the answer.
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ArrowUp, FileText, Mic, Globe, Image as ImageIcon, Megaphone, Paperclip, Video, X } from "lucide-react";
import { post } from "../lib/api";
import { useVideoOn } from "../lib/hooks";
import { moduleHref } from "../lib/projects";
import { readUiLang } from "../lib/setupCopy";
import { Mascot } from "./Mascot";
import { cueMascot } from "../lib/cue";
import { markAutoRun } from "./ModulePrompt";
import { ACCEPT_ALL, useReferenceUpload } from "./References";
import { cx } from "./ui";

const Speech = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
const SPEECH_LANG = { en: "en-IN", hi: "hi-IN", te: "te-IN", ta: "ta-IN" };

// Claude translations: need a native speaker's check before launch, like the rest of setupCopy.
const WORDS = {
  en: { placeholder: "What do you need today?", hint: "Ask for something to make, or ask how your campaigns are doing, in any language.", which: "What should I make?" },
  hi: { placeholder: "आज आपको क्या चाहिए?", hint: "किसी भी भाषा में लिखिए, जैसे किसी दोस्त से कहते हैं।", which: "क्या बनाऊँ?" },
  te: { placeholder: "ఈ రోజు మీకు ఏం కావాలి?", hint: "ఏ భాషలోనైనా, స్నేహితుడికి చెప్పినట్టు రాయండి.", which: "ఏం చేయాలి?" },
  ta: { placeholder: "இன்று உங்களுக்கு என்ன வேண்டும்?", hint: "எந்த மொழியிலும், நண்பரிடம் சொல்வது போல எழுதுங்கள்.", which: "எதைச் செய்யட்டும்?" },
};

const CHOICES = [
  { module: "pictures", label: "A picture", icon: ImageIcon },
  { module: "page", label: "A website page", icon: Globe },
  { module: "campaigns", label: "An ad", icon: Megaphone },
  { module: "videos", label: "A short video", icon: Video },
];

// The next festival worth a poster, by month (approximate; good enough to suggest, never to schedule).
const FESTIVALS = [
  [0, "Sankranti"], [1, "Valentine's Day"], [2, "Holi"], [3, "Ugadi"], [4, "summer"], [5, "monsoon"],
  [6, "monsoon"], [7, "Independence Day"], [8, "Ganesh Chaturthi"], [9, "Dussehra"], [10, "Christmas"], [11, "New Year"],
];
const festival = (d = new Date()) => FESTIVALS[(d.getMonth() + (d.getDate() > 20 ? 1 : 0)) % 12][1];

/** Up to four starters, from what is missing first. Each is a sentence the box sends as if typed. */
export function starters({ hasPage, waiting, modules, videoOn = false }) {
  const out = [];
  const has = (k) => !modules?.length || modules.includes(k);
  if (waiting > 0) out.push({ text: `Reply to ${waiting === 1 ? "the customer" : `the ${waiting} customers`} waiting`, to: "/app/leads" });
  if (!hasPage && has("page")) out.push({ text: "Make my website page" });
  const f = festival();
  out.push({ text: `A ${f} offer poster` });
  if (has("campaigns")) out.push({ text: "Run a ₹500 ad this week" });
  if (hasPage && out.length < 4) out.push({ text: "How are my ads doing?" });
  if (videoOn && out.length < 4) out.push({ text: "A 15-second video of my shop" });
  return out.slice(0, 4);
}

export function AskBox({ hasPage, waiting = 0, modules = [], chips: showChips = true, compact = false }) {
  const navigate = useNavigate();
  const lang = readUiLang();
  const w = WORDS[lang] || WORDS.en;
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const failed = useRef(false);
  const [listening, setListening] = useState(false);
  const recRef = useRef(null);
  const [unsure, setUnsure] = useState(null);  // the sentence, while the three choices are showing
  const ref = useRef(null);
  const fileRef = useRef(null);
  const [reply, setReply] = useState(null);  // {q, text, module}: an answer to a question about their own numbers
  const [refs, setRefs] = useState([]);  // pictures or documents attached as a reference (owner, 2026-11-29)
  const [uploading, upload] = useReferenceUpload((r) => setRefs((all) => [...all, r]));
  const videoOn = useVideoOn();
  const chips = useMemo(() => starters({ hasPage, waiting, modules, videoOn: videoOn === true }), [hasPage, waiting, modules, videoOn]);

  const open = (module, prompt) => {
    if (["pictures", "page", "campaigns", "videos", "calls"].includes(module)) markAutoRun(prompt, refs);
    navigate(moduleHref(module, prompt));
  };
  const ask = async (sentence) => {
    const q = (sentence ?? text).trim();
    if (!q || busy || uploading) return;
    setBusy(true);
    try {
      const r = await post("/api/route", { text: q });
      if (r.answer) { setReply({ q, text: r.answer, module: r.module }); setText(""); return; }
      if (r.sure === false) { setUnsure(q); setText(q); return; }
      open(r.module, r.prompt);
    } catch (e) { toast.error(e.message); failed.current = true; cueMascot("sorry", "Hmm, that didn't work. Try again?", 5000); } finally { setBusy(false); }
  };

  // The Home mascot shows what the box is doing: listening, thinking, then pleased with an answer.
  useEffect(() => {
    if (listening) cueMascot("happy", "I'm listening. Go on…");
    else if (busy) cueMascot("thinking", "Thinking…");
    else if (reply) cueMascot("cheer", "Found it. Have a look.", 5000);
    else if (failed.current) failed.current = false;  // keep the "sorry" face for its few seconds
    else cueMascot(null);
  }, [listening, busy, reply]);

  // Speak instead of typing (owner, 2026-12-05): the browser's own speech-to-text, then the same ask as typing.
  const listen = () => {
    if (listening) { recRef.current?.stop(); return; }
    const rec = new Speech();
    rec.lang = SPEECH_LANG[lang] || "en-IN";
    rec.interimResults = true;
    let said = "";
    rec.onresult = (e) => { said = [...e.results].map((r) => r[0].transcript).join(" "); setText(said); };
    rec.onerror = (e) => { if (e.error === "not-allowed") toast.error("Allow the microphone to talk to AIMVA."); };
    rec.onend = () => { setListening(false); if (said.trim()) ask(said); };
    recRef.current = rec;
    setReply(null); setUnsure(null); setListening(true);
    rec.start();
  };

  return (
    <section aria-label="Ask AIMVA" className={compact ? "" : "max-w-3xl"}>
      <form onSubmit={(e) => { e.preventDefault(); ask(); }}
        className={cx("flex items-end gap-2 bg-surface ring-1 focus-within:ring-2 focus-within:ring-brand/50", compact ? "rounded-xl p-1 pl-3 ring-line" : "rounded-[14px] p-2 pl-4 ring-field")}>
        <textarea ref={ref} rows={1} value={text} maxLength={1000} disabled={busy} aria-label={w.placeholder} placeholder={w.placeholder}
          onChange={(e) => { setText(e.target.value); setUnsure(null); setReply(null); e.target.style.height = "auto"; e.target.style.height = `${Math.min(e.target.scrollHeight, 132)}px`; }}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } }}
          className={cx("block max-h-[132px] flex-1 resize-none bg-transparent text-sm text-strong placeholder:text-muted focus:outline-none", compact ? "min-h-[32px] py-1.5" : "min-h-[40px] py-2 sm:text-base")} />
        <input ref={fileRef} type="file" multiple hidden accept={ACCEPT_ALL} onChange={(e) => { upload([...e.target.files]); e.target.value = ""; }} />
        <button type="button" onClick={() => fileRef.current?.click()} disabled={busy || uploading} aria-label="Attach a reference file"
          title="Add a reference: a picture, PDF, Word or text file"
          className={cx(compact ? "size-8" : "size-10", "grid shrink-0 place-items-center rounded-[10px] text-muted hover:bg-surface-2 hover:text-strong", uploading && "animate-pulse")}>
          <Paperclip className="size-5" />
        </button>
        {Speech && (
          <button type="button" onClick={listen} disabled={busy} aria-label={listening ? "Stop listening" : "Speak your question"} aria-pressed={listening}
            title="Talk instead of typing"
            className={cx(compact ? "size-8" : "size-10", "grid shrink-0 place-items-center rounded-[10px] text-muted hover:bg-surface-2 hover:text-strong", listening && "animate-pulse bg-accent-soft text-strong")}>
            <Mic className="size-5" />
          </button>
        )}
        <button type="submit" disabled={!text.trim() || busy || uploading} aria-label="Ask"
          className={cx(compact ? "size-8" : "size-10", "grid shrink-0 place-items-center rounded-[10px] bg-accent text-accent-ink transition-opacity disabled:opacity-40", busy && "animate-pulse")}>
          <ArrowUp className="size-5" strokeWidth={2.2} />
        </button>
      </form>
      {refs.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-2" aria-label="Attached files">
          {refs.map((r) => (
            <li key={r.id} className="flex items-center gap-2 rounded-lg bg-surface-2 py-1 pl-1 pr-2 text-sm text-ink">
              {r.kind === "image" ? <img src={r.url} alt="" className="size-8 rounded object-cover" /> : <span className="grid size-8 place-items-center rounded bg-surface"><FileText className="size-4 text-muted" /></span>}
              <span className="max-w-[12rem] truncate">{r.filename}</span>
              <button type="button" onClick={() => setRefs((all) => all.filter((x) => x.id !== r.id))} aria-label={`Remove ${r.filename}`} className="text-muted hover:text-strong"><X className="size-3.5" /></button>
            </li>
          ))}
        </ul>
      )}

      {reply && (
        <div className="mt-3 rounded-[14px] bg-surface-2 p-4" role="status" aria-live="polite">
          <p className="mb-2 text-sm font-medium text-muted">{reply.q}</p>
          <p className="whitespace-pre-line text-base text-strong">{reply.text}</p>
          <div className="mt-3 flex gap-2">
            {reply.module && <button type="button" onClick={() => navigate(moduleHref(reply.module))}
              className="h-8 rounded-full bg-surface px-3 text-sm font-medium text-strong ring-1 ring-line hover:ring-field">Open {reply.module}</button>}
            <button type="button" onClick={() => setReply(null)} className="h-8 rounded-full px-3 text-sm text-muted hover:text-strong">Close</button>
          </div>
        </div>
      )}
      {unsure ? (
        <div className="mt-3" role="group" aria-label={w.which}>
          <p className="mb-2 flex items-center gap-2 text-sm text-muted"><Mascot mood="confused" size={34} arrive="pop" alive={false} /> {w.which}</p>
          <div className="flex flex-wrap gap-2">
            {CHOICES.filter((c) => (c.module !== "videos" || videoOn === true) && (!modules?.length || modules.includes(c.module) || c.module === "pictures")).map((c) => (
              <button key={c.module} type="button" onClick={() => open(c.module, unsure)}
                className="inline-flex h-9 items-center gap-2 rounded-full bg-surface-2 px-3.5 text-sm font-medium text-strong hover:bg-accent-soft">
                <c.icon className="size-4 text-muted" /> {c.label}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <>
          {!compact && <p className="mt-2 px-1 text-xs text-muted">{w.hint}</p>}
          {showChips && <div className="mt-3 flex flex-wrap gap-2">
            {chips.map((c) => (
              <button key={c.text} type="button" disabled={busy}
                onClick={() => (c.to ? navigate(c.to) : ask(c.text))}
                className="h-8 rounded-full px-3 text-sm text-ink ring-1 ring-line hover:bg-surface-2 hover:ring-field">
                {c.text}
              </button>
            ))}
          </div>}
        </>
      )}
    </section>
  );
}
