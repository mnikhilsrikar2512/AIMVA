// Calls (design.md v3 7.3): one prompt writes the call assistant's script for this business; the script fills the
// canvas as the call it will make, and the changes panel takes every change after that. Lines can also be edited in
// place. "Turn on" lets the assistant call back anyone who leaves a number.
import { Suspense, lazy, useEffect, useRef, useState } from "react";
import { useUrlView } from "../../lib/nav";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Mic, MoreHorizontal, Phone, PhoneIncoming, PhoneOff, Play, Square, Plus, Send, X } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "../../components/shadcn/dropdown-menu";
import { Tooltip } from "../../components/shadcn/tooltip";
import { Button, Field, ListSkeleton, Modal, PageHeader, Tabs, cx } from "../../components/ui";
import { LoadError } from "../../components/LoadError";
import { ModulePrompt } from "../../components/ModulePrompt";
import { ChangesPanel, CompareText, ModuleFrame, ToolbarTitle, usePanelOpen } from "../../components/ModuleChanges";
import { api, get, patch, post, put } from "../../lib/api";
import { timeAgo, useAction, useApi } from "../../lib/hooks";
import { speakWithPulse } from "../../lib/audio";
import { CallNotes, callHeadline } from "../../components/CallNotes";
import { LimitStage, UsageNote, useLimitReached } from "../../components/Usage";
import { useMeter } from "../../lib/usage";
import { limitWords } from "../../lib/limits";

const SpeechRecognition = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);
const CanRecord = typeof window !== "undefined" && !!window.MediaRecorder && !!navigator.mediaDevices?.getUserMedia;
const VoiceOrb = lazy(() => import("../../components/VoiceOrb"));
const SCRIPT = ["name", "language", "greeting", "instructions", "questions", "handoff_number"];
const STATUS = { completed: "Finished", handoff: "Handed to you", active: "On the call", scheduled: "Waiting for 9 am", failed: "Didn't connect",
  busy: "Busy, call later", declined: "Not interested", opted_out: "Asked not to be called", no_answer: "No one spoke", voicemail: "Voicemail, no message left",
  missed: "Didn't pick up", ended: "Hung up part-way" };

/** A line of the script that becomes a text box when clicked (edit directly, design.md 7.3). */
function EditLine({ value, onSave, label, multiline, className, onRemove }) {
  const [draft, setDraft] = useState(null);
  const save = () => { const v = (draft ?? "").trim(); setDraft(null); if (v && v !== value) onSave(v); };
  if (draft !== null) {
    const Tag = multiline ? "textarea" : "input";
    return (
      <Tag autoFocus aria-label={label} value={draft} rows={multiline ? 3 : undefined} onChange={(e) => setDraft(e.target.value)} onBlur={save}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); save(); } if (e.key === "Escape") setDraft(null); }}
        className={cx("block w-full resize-y rounded-md bg-surface px-2 py-1 text-strong ring-2 ring-brand/40 focus:outline-none", className)} />
    );
  }
  return (
    <span className="group flex items-start gap-1">
      <button type="button" onClick={() => setDraft(value || "")} title="Click to edit"
        className={cx("min-w-0 flex-1 rounded-md px-2 py-1 text-left hover:bg-surface-2", !value && "text-muted", className)}>{value || "Add…"}</button>
      {onRemove && (
        <Tooltip content="Remove"><button type="button" aria-label={`Remove: ${value}`} onClick={onRemove}
          className="mt-1 grid size-6 shrink-0 place-items-center rounded text-muted opacity-0 hover:text-danger focus:opacity-100 group-hover:opacity-100"><X className="size-3.5" /></button></Tooltip>
      )}
    </span>
  );
}

const KINDS = ["new_lead", "inbound", "reminder", "winback"];

/** The four kinds of call (owner, 2026-12-03: not one script for every call). The assistant picks one for each call by
 *  itself; each has its own first words, goal and questions. A new lead callback's are the assistant's own. */
function CallTypes({ agent, save }) {
  const [kind, setKind] = useState("new_lead");
  const types = agent.call_types || {};
  const t = types[kind];
  if (!t) return null;
  const isNew = kind === "new_lead";
  const saveType = (fields) => {
    if (isNew && ("opener" in fields || "questions" in fields)) {
      return save({ ...("opener" in fields ? { greeting: fields.opener } : {}), ...("questions" in fields ? { questions: fields.questions } : {}) });
    }
    const { opener, goal, questions, on } = { ...t, ...fields };
    return save({ call_types: { [kind]: { opener, goal, questions, on } } });
  };
  return (
    <div>
      <Tabs value={kind} onChange={setKind} tabs={KINDS.filter((k) => types[k]).map((k) => ({ value: k, label: types[k].label + (types[k].on ? "" : " (off)") }))} />
      <div className="mt-3 rounded-xl bg-surface-2/60 p-4">
        <div className="flex items-start gap-3">
          <p className="min-w-0 flex-1 text-sm text-muted"><span className="font-medium text-strong">When it's used: </span>{t.when}</p>
          {!isNew && (
            <button type="button" role="switch" aria-checked={t.on} aria-label={`Use ${t.label} calls`} onClick={() => saveType({ on: !t.on })}
              className={cx("relative h-6 w-10 shrink-0 rounded-full transition", t.on ? "bg-strong" : "bg-ink/15")}>
              <span className={cx("absolute top-0.5 size-5 rounded-full bg-white shadow transition-all", t.on ? "left-[18px]" : "left-0.5")} />
            </button>
          )}
        </div>
        {!isNew && !t.on && <p className="mt-2 text-xs text-muted">Off: these calls use the new lead callback instead.</p>}
        <dl className="mt-3 grid grid-cols-[6rem_1fr] items-start gap-y-1 text-sm">
          <dt className="pt-1 text-muted">Goal</dt>
          <dd><EditLine label={`${t.label} goal`} value={t.goal} multiline onSave={(v) => saveType({ goal: v })} className="text-ink" /></dd>
        </dl>
        <ol className="mt-3 space-y-1 border-l-2 border-line pl-3 text-body-lg leading-relaxed">
          <li><EditLine label="First words" value={t.opener} multiline onSave={(v) => saveType({ opener: v })} className="text-strong" /></li>
          {t.questions.map((q, i) => (
            <li key={`${kind}-${i}-${q}`} className="flex items-start gap-1">
              <span className="w-5 shrink-0 pt-1 text-right text-xs tabular-nums text-muted">{i + 1}</span>
              <span className="min-w-0 flex-1"><EditLine label={`Question ${i + 1}`} value={q}
                onSave={(v) => saveType({ questions: t.questions.map((x, j) => (j === i ? v : x)) })}
                onRemove={t.questions.length > 1 ? () => saveType({ questions: t.questions.filter((_, j) => j !== i) }) : undefined} /></span>
            </li>
          ))}
        </ol>
        <button type="button" className="mt-2 pl-9 text-sm font-medium text-brand hover:underline"
          onClick={() => saveType({ questions: [...t.questions, "Is there anything else we should know?"] })}>Add a question</button>
      </div>
    </div>
  );
}

/** Pick the assistant's voice from six, hearing each first (owner, 2026-11-29: "keep all six and let the user pick"). */
function VoicePicker({ agent, onPicked, readOnly }) {
  const { data: voices } = useApi(`/api/voice/voices?lang=${encodeURIComponent(agent.language)}`, []);
  const [playing, setPlaying] = useState(null);
  const audio = useRef(null);
  useEffect(() => () => audio.current?.pause(), []);
  const play = (v) => {
    audio.current?.pause();
    if (playing === v.key || !v.sample_url) return setPlaying(null);
    const a = new Audio(v.sample_url);
    a.onended = () => setPlaying(null); a.onerror = () => { setPlaying(null); toast.error("Couldn't play that sample."); };
    audio.current = a; setPlaying(v.key); a.play().catch(() => setPlaying(null));
  };
  const pick = async (v) => {
    if (readOnly || v.key === agent.voice) return;
    try { onPicked(await put(`/api/voice/agents/${agent.id}/voice`, { voice: v.key })); toast.success(`${v.label} will speak on your calls.`); }
    catch (e) { toast.error(e.message); }
  };
  if (!voices.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Voice">
      {voices.map((v) => (
        <span key={v.key} className={cx("inline-flex items-center rounded-full ring-1", agent.voice === v.key ? "bg-accent-soft ring-brand" : "ring-line hover:ring-field")}>
          <button type="button" role="radio" aria-checked={agent.voice === v.key} onClick={() => pick(v)} disabled={readOnly}
            className={cx("py-1 pl-3 pr-1 text-sm", agent.voice === v.key ? "font-medium text-brand" : "text-ink")}>{v.label}</button>
          {v.sample_url && (
            <button type="button" onClick={() => play(v)} aria-label={playing === v.key ? `Stop ${v.label}` : `Hear ${v.label}`} title={playing === v.key ? "Stop" : "Hear it"}
              className="grid size-7 place-items-center rounded-full text-muted hover:text-strong">
              {playing === v.key ? <Square className="size-3" /> : <Play className="size-3.5" />}
            </button>
          )}
        </span>
      ))}
    </div>
  );
}

/** Incoming calls (owner, 2026-11-29): a lead rings the business number and the assistant picks up. */
function IncomingCalls({ phoneLine }) {
  const { data, setData } = useApi(phoneLine ? "/api/voice/incoming" : null, null);
  const [busy, run] = useAction();
  if (!phoneLine) return null;
  if (!data) return null;
  const copy = async () => { try { await navigator.clipboard.writeText(data.url); toast.success("Link copied"); } catch { toast(data.url); } };
  return (
    <div className="mb-6 rounded-xl bg-surface-2/60 p-4 text-sm">
      <p className="font-medium text-strong">{data.on ? `Answers calls to ${data.number}` : "Answer calls to your number"}</p>
      <p className="mt-1 text-muted">{data.on ? "When a lead rings, the assistant picks up, asks its questions and books a time, in their language."
        : `When a lead rings ${data.number || "your business number"}, the assistant picks up, asks its questions and books a time.`}</p>
      {!data.on && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button size="sm" busy={busy} onClick={() => run(async () => setData(await post("/api/voice/incoming/connect")), "The assistant now answers your number.")}><PhoneIncoming className="size-4" /> Answer my number</Button>
          <button type="button" onClick={copy} className="text-xs font-medium text-muted hover:text-strong hover:underline">Or copy the link for your phone line's incoming-call setting</button>
        </div>
      )}
    </div>
  );
}

/** Listen to one spoken answer in any browser: stops by itself after a pause, then hands back the recording. */
function recordAnswer({ levelRef, onSpeechStart }) {
  let stopNow, cancelled = false;
  const done = (async () => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find((t) => MediaRecorder.isTypeSupported?.(t));
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Uint8Array(analyser.fftSize);
    const chunks = [];
    const started = Date.now();
    let spoke = false, quietSince = 0, raf;
    const stop = () => rec.state === "recording" && rec.stop();
    stopNow = stop;
    const tick = () => {
      analyser.getByteTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) { const v = (buf[i] - 128) / 128; sum += v * v; }
      const level = Math.min(1, Math.sqrt(sum / buf.length) * 6);
      levelRef.current = level;
      const now = Date.now();
      if (level > 0.12) { if (!spoke) onSpeechStart?.(); spoke = true; quietSince = 0; }
      else if (spoke) quietSince ||= now;
      if ((spoke && quietSince && now - quietSince > SILENCE_MS) || (!spoke && now - started > NO_ANSWER_MS) || now - started > MAX_ANSWER_MS) return stop();
      raf = requestAnimationFrame(tick);
    };
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const ended = new Promise((resolve) => { rec.onstop = resolve; });
    rec.start(250); tick();
    await ended;
    cancelAnimationFrame(raf); levelRef.current = 0;
    stream.getTracks().forEach((t) => t.stop()); ctx.close().catch(() => {});
    if (cancelled || !spoke || !chunks.length) return null;
    const blob = new Blob(chunks, { type: rec.mimeType || type || "audio/webm" });
    return { blob, ext: /mp4/.test(blob.type) ? "m4a" : /ogg/.test(blob.type) ? "ogg" : "webm" };
  })();
  return { done, stop: () => stopNow?.(), cancel: () => { cancelled = true; stopNow?.(); } };
}

const SILENCE_MS = 1600;     // a pause this long ends the answer (long enough for a breath mid-sentence)
const NO_ANSWER_MS = 9000;   // nobody spoke: stop listening and wait for a tap
const MAX_ANSWER_MS = 25000; // the server's speech-to-text takes answers under 30 seconds
const STATE_TEXT = { idle: "Tap the mic to talk", speaking: "Speaking… tap to interrupt", listening: "Listening… just talk", thinking: "Thinking…", ended: "Call ended" };

/** A practice call in the browser, hands-free like a real call: it listens after it speaks and replies when you pause.
 *  Works in every browser (the server hears the recording); typing still works. Nothing is dialled. */
// Live listening (owner, 2026-12-03: "real-time calls"): the microphone streams to the server as 16 kHz PCM and the
// speech engine's own voice detection decides when the caller has finished, so the reply starts about a second sooner.
const CanLive = typeof window !== "undefined" && !!window.AudioWorkletNode && !!window.WebSocket && !!navigator.mediaDevices?.getUserMedia;
const WORKLET = `class Tap extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor('tap',Tap)`;

async function openLive(callId, { levelRef, onEvent }) {
  const { token } = await post(`/api/voice/calls/${callId}/live-token`);
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/public/voice/live/${token}`);
  ws.binaryType = "arraybuffer";
  await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error("live")); });
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
  const ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" })));
  const tap = new AudioWorkletNode(ctx, "tap");
  ctx.createMediaStreamSource(stream).connect(tap);
  const ratio = ctx.sampleRate / 16000;  // a browser that ignored the 16 kHz request: resample on the way
  let sending = false, buf = [];
  tap.port.onmessage = (e) => {
    const f = e.data;
    let sum = 0;
    for (let i = 0; i < f.length; i++) sum += f[i] * f[i];
    if (sending) levelRef.current = Math.min(1, Math.sqrt(sum / f.length) * 6);
    for (let i = 0; i < f.length / ratio; i++) buf.push(f[Math.floor(i * ratio)]);
    if (buf.length >= 1600) {  // 100 ms
      const out = new Int16Array(buf.length);
      for (let i = 0; i < buf.length; i++) out[i] = Math.max(-1, Math.min(1, buf[i])) * 0x7fff;
      buf = [];
      if (sending && ws.readyState === 1) ws.send(out.buffer);
    }
  };
  ws.onmessage = (e) => { try { onEvent(JSON.parse(e.data)); } catch { /* not JSON */ } };
  ws.onclose = () => onEvent({ type: "closed" });
  const close = () => { sending = false; try { ws.close(); } catch { /* closed */ } stream.getTracks().forEach((t) => t.stop()); ctx.close().catch(() => {}); };
  return { setSending: (on) => { sending = on; if (!on) levelRef.current = 0; }, close };
}

function TestCall({ agent, onEnded }) {
  const [call, setCall] = useState(null);
  const [messages, setMessages] = useState([]);
  const [state, setState] = useState("idle");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, run] = useAction();
  const level = useRef(0);
  const stopSpeech = useRef(null);
  const recRef = useRef(null);
  const callRef = useRef(null);
  const endRef = useRef(null);
  const liveRef = useRef(null);  // the open live-listening session, if any
  const canTalk = CanRecord || !!SpeechRecognition;
  useEffect(() => { endRef.current?.scrollIntoView({ block: "end" }); }, [messages, state]);
  useEffect(() => () => { recRef.current?.cancel(); stopSpeech.current?.(); liveRef.current?.close(); }, []);
  const active = call?.status === "active";

  const listen = () => {
    const c = callRef.current;
    if (!c || c.status !== "active" || !canTalk) return setState(c?.status === "active" ? "idle" : "ended");
    setError(""); setState("listening");
    if (liveRef.current) { liveRef.current.setSending(true); return; }  // live: just open the microphone again
    if (c.listens && CanRecord) {
      const r = recordAnswer({ levelRef: level });
      recRef.current = r;
      r.done.then((got) => {
        recRef.current = null;
        if (!got) return setState((s) => (s === "listening" ? "idle" : s));
        const form = new FormData();
        form.append("audio", got.blob, `answer.${got.ext}`);
        turn(() => api(`/api/voice/calls/${c.id}/listen`, { method: "POST", form }), true);
      }).catch(() => { recRef.current = null; setState("idle"); setError("The microphone is blocked. Allow it in the browser, or type your answer."); });
      return;
    }
    const rec = new SpeechRecognition();
    rec.lang = agent.language; rec.interimResults = false;
    rec.onresult = (e) => send(e.results[0][0].transcript);
    rec.onend = () => setState((s) => (s === "listening" ? "idle" : s));
    rec.onerror = () => setState("idle");
    recRef.current = { stop: () => rec.stop(), cancel: () => rec.abort() };
    rec.start();
  };
  const speak = (t, audioUrl, then) => {
    stopSpeech.current?.(); setState("speaking"); liveRef.current?.setSending(false);  // never hear itself
    stopSpeech.current = speakWithPulse(t, { voiceOn: true, lang: agent.language, levelRef: level, audioUrl, onEnd: then });
  };
  const replied = (d) => {
    callRef.current = { ...d.call, listens: callRef.current?.listens };
    setCall(callRef.current);
    setMessages((m) => [...m, ...(d.heard ? [{ role: "user", text: d.heard }] : []), { role: "agent", text: d.reply }]);
    const going = d.status === "active";
    speak(d.reply, d.audio_url, () => (going ? listen() : setState("ended")));
    if (!going) onEnded?.();
  };
  const turn = (request, spoken) => {
    setState("thinking");
    request().then(replied).catch((e) => {
      setState("idle");
      setError(e?.message || "Something went wrong. Try again.");
      if (spoken && e?.status === 422) setError("I didn't catch that. Tap the mic and try again.");
    });
  };
  const onLive = (m) => {
    if (m.type === "thinking") { liveRef.current?.setSending(false); setState("thinking"); }
    else if (m.type === "reply") replied(m);
    else if (m.type === "error" || m.type === "closed") {
      if (!liveRef.current) return;
      liveRef.current.close(); liveRef.current = null;  // carry on by recording each answer instead
      if (callRef.current?.status === "active" && m.type === "error") { setError(m.message || ""); setState("idle"); }
    }
  };
  const [kind, setKind] = useState("new_lead");
  const minutesOut = useLimitReached("voice_minutes");
  const types = agent.call_types || {};
  const start = () => run(async () => {
    const d = await post(`/api/voice/agents/${agent.id}/calls`, { kind, incoming: kind === "inbound" });
    callRef.current = { ...d.call, listens: !!d.listens && CanRecord };
    setCall(callRef.current);
    setMessages([{ role: "agent", text: d.reply }]);
    if (d.live && CanLive) {
      try { liveRef.current = await openLive(d.call.id, { levelRef: level, onEvent: onLive }); } catch { liveRef.current = null; }
    }
    speak(d.reply, d.audio_url, listen);
  });
  const send = (t) => {
    if (!t.trim() || !callRef.current) return;
    setText(""); stopSpeech.current?.(); recRef.current?.cancel();
    setMessages((m) => [...m, { role: "user", text: t }]);
    turn(() => post(`/api/voice/calls/${callRef.current.id}/turn`, { text: t }), false);
  };
  const tapOrb = () => {
    if (state === "speaking") { stopSpeech.current?.(); return listen(); }
    if (state === "listening") return liveRef.current ? undefined : recRef.current?.stop();
    if (state === "idle") return listen();
  };
  const end = () => run(async () => {
    stopSpeech.current?.(); recRef.current?.cancel(); liveRef.current?.close(); liveRef.current = null;
    const c = await post(`/api/voice/calls/${call.id}/end`);
    callRef.current = c; setCall(c); setState("ended"); onEnded?.();
  });

  if (!call && minutesOut) return <div className="py-6"><LimitStage meter="voice_minutes" compact /></div>;
  if (!call) {
    return (
      <div className="flex flex-col items-center py-6 text-center">
        <div className="grid size-28 place-items-center rounded-full bg-accent-soft"><Phone className="size-10 text-strong" /></div>
        <p className="mt-5 max-w-sm text-sm text-muted">
          {canTalk ? "It talks first, then listens. Just answer out loud and pause when you're done, like a real call. Any language it speaks works." : "This browser can't use the microphone, so you'll type your answers."} Nothing is dialled.
        </p>
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
          <select className="input w-auto" value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Kind of call to practise">
            {KINDS.filter((k) => types[k]).map((k) => <option key={k} value={k}>{types[k].label}</option>)}
          </select>
          <Button busy={busy} onClick={start}>{kind === "inbound" ? <PhoneIncoming className="size-4" /> : <Phone className="size-4" />} Start the call</Button>
        </div>
        <UsageNote meter="voice_minutes" className="mt-3" />
      </div>
    );
  }
  return (
    <div className="flex h-[min(72vh,620px)] flex-col">
      <div className="flex flex-col items-center pt-2">
        <button type="button" onClick={tapOrb} disabled={!active || state === "thinking" || !canTalk} aria-label={STATE_TEXT[state]}
          className={cx("relative grid size-40 place-items-center rounded-full transition", state === "listening" && "ring-4 ring-brand/40", active && canTalk && "cursor-pointer")}>
          <Suspense fallback={<div className="size-32 rounded-full bg-accent-soft" />}>
            <VoiceOrb level={level} state={state === "idle" ? "idle" : state} sentiment={call.sentiment} className="absolute inset-0" />
          </Suspense>
          {state === "listening" && <Mic className="relative size-8 text-white drop-shadow" />}
        </button>
        <p className={cx("mt-2 text-sm font-medium", state === "listening" ? "text-strong" : "text-muted")} aria-live="polite">{STATE_TEXT[active ? state : "ended"]}</p>
        {error && <p className="mt-1 text-sm text-danger">{error}</p>}
      </div>
      <div className="mt-4 min-h-0 flex-1 space-y-1.5 overflow-y-auto rounded-md bg-surface-2/60 p-3">
        {messages.map((m, i) => (
          <div key={i} className={cx("flex", m.role === "user" ? "justify-end" : "justify-start")}>
            <p className={cx("max-w-[80%] rounded-2xl px-3.5 py-2 text-body-lg leading-relaxed", m.role === "agent" ? "rounded-bl-sm bg-surface text-ink" : "rounded-br-sm bg-accent-soft text-strong")}>{m.text}</p>
          </div>
        ))}
        {!active && <p className="text-center text-xs text-muted">Practice only: nothing was saved as a lead or booking. Real calls do that.</p>}
        <div ref={endRef} />
      </div>
      {active ? (
        <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(text); }}>
          <input className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder="Or type your answer" aria-label="Your answer" />
          <Button type="submit" variant="ghost" disabled={!text.trim() || state === "thinking"} aria-label="Send"><Send className="size-4" /></Button>
          <Button type="button" variant="danger" className="shrink-0 whitespace-nowrap" onClick={end}><span className="flex items-center gap-1.5"><PhoneOff className="size-4" /> End call</span></Button>
        </form>
      ) : <Button className="mt-3 self-center" variant="ghost" onClick={() => { setCall(null); callRef.current = null; setMessages([]); setState("idle"); }}>Practise again</Button>}
    </div>
  );
}

/** Call minutes at their limit: calls (real and practice) wait until more open up. One line, with the way out. */
function CallsPaused() {
  const m = useMeter("voice_minutes");
  if (m?.level !== "out") return <UsageNote meter="voice_minutes" className="mb-4" />;
  return (
    <p className="mb-4 text-sm text-warm" role="status">
      {limitWords(m).line} {m.window === "day" || m.window === "month" ? "Calls wait until then." : "Calls wait until you choose a plan."}{" "}
      <Link to="/app/settings?tab=usage" className="font-medium text-brand hover:underline">See usage</Link>
    </p>
  );
}

export default function VoiceAgent() {
  const navigate = useNavigate();
  const { data: agents, setData: setAgents, loading, error, reload } = useApi("/api/voice/agents", []);
  const { data: languages } = useApi("/api/voice/languages", {});
  const { data: calls, reload: reloadCalls } = useApi("/api/voice/calls", []);
  const { data: integrations } = useApi("/api/integrations", []);
  const [params] = useSearchParams();
  const given = useRef(params.get("prompt") || "");
  const [selId, setSelId] = useState(null);
  const agent = agents.find((a) => a.id === selId) || agents[0] || null;
  const { data: versions, setData: setVersions, reload: reloadVersions, loading: vLoading } = useApi(agent ? `/api/versions/call_script/${agent.id}` : null, []);
  const [view, setView, , , setUrl] = useUrlView(null);  // prompt | work, in the address (plan S7)
  const [busy, setBusy] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [panelOpen, togglePanel] = usePanelOpen();
  const [comparing, setComparing] = useState(null);
  const [practice, setPractice] = useState(false);
  const [dial, setDial] = useState(null);
  const [viewCall, setViewCall] = useState(null);
  const phoneLine = integrations.find((i) => i.provider === "twilio")?.connected;

  useEffect(() => {  // first visit: the prompt; once a script was written from one, the script
    if (loading || view || (agent && vLoading)) return;
    setView(given.current || !agent || !versions.length ? "prompt" : "work");
    if (params.get("prompt")) setUrl({ prompt: null }, { replace: true });
  }, [loading, vLoading, agent?.id]);  // eslint-disable-line react-hooks/exhaustive-deps

  const replaced = (a) => { setAgents((all) => (all.some((x) => x.id === a.id) ? all.map((x) => (x.id === a.id ? a : x)) : [...all, a])); setSelId(a.id); reloadVersions(); };
  const write = async (prompt, refs = []) => {
    setBusy(true);
    try { replaced(await post("/api/calls/script", { prompt, agent_id: agent?.id ?? null, references: refs.filter((r) => r.kind === "document").map((r) => r.id) })); setView("work"); }
    catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };
  const change = async (request) => {
    setBusy(true);
    try { replaced(await post(`/api/calls/script/change${agent ? `?agent_id=${agent.id}` : ""}`, { request })); return true; }
    catch (e) { toast.error(e.message); return false; } finally { setBusy(false); }
  };
  const save = async (fields) => {
    try { replaced(await put(`/api/voice/agents/${agent.id}`, { ...Object.fromEntries(SCRIPT.map((k) => [k, agent[k]])), ...fields })); }
    catch (e) { toast.error(e.message); }
  };
  const restore = async (v) => { try { replaced(await post(`/api/versions/${v.id}/restore`)); toast(`Back to v${v.number}.`); } catch (e) { toast.error(e.message); } };
  const compare = async (v) => {
    setComparing({ v, before: null });
    try { const d = await get(`/api/versions/${v.id}`); setComparing({ v, before: d.data }); } catch (e) { toast.error(e.message); setComparing(null); }
  };
  const plain = (s) => s && ({ Speaks: languages[s.language] || s.language, "First words": s.greeting, Questions: (s.questions || []).map((q, i) => `${i + 1}. ${q}`).join("\n"),
    "How it talks": s.instructions, "Hands over to": s.handoff_number || "Nobody yet" });
  const setEnabled = async (enabled) => {
    setSwitching(true);
    try { const a = await patch(`/api/voice/agents/${agent.id}/enabled`, { enabled }); setAgents((all) => all.map((x) => (x.id === a.id ? a : x))); toast(enabled ? "Call-backs are on." : "Call-backs are off."); }
    catch (e) { toast.error(e.message); } finally { setSwitching(false); }
  };

  if (view === null) return <><PageHeader title="Calls" /><ListSkeleton /></>;
  if (error && !agents.length) return <><PageHeader title="Calls" /><LoadError error={error} what="your call assistant" onRetry={reload} /></>;

  if (view === "prompt") {
    return (
      <div>
        <PageHeader title="Calls" />
        <ModulePrompt moduleKey="calls" given={given.current} busy={busy} submitLabel="Write the call" onSubmit={write}
          outcome="You'll get the call your assistant makes to every new lead: what it says first and what it asks. Nobody is called until you turn it on."
          secondary={agent && <button type="button" className="font-medium text-brand hover:underline" onClick={() => setView("work")}>Use the current script instead</button>} />
      </div>
    );
  }

  const mine = calls.filter((c) => c.agent_id === agent?.id);
  const toolbar = (
    <>
      <ToolbarTitle status={agent?.enabled ? "On" : "Off"}>
        {agents.length > 1 ? (
          <select className="rounded-md bg-transparent pr-6 text-sm font-medium text-strong hover:bg-surface-2" value={agent?.id} onChange={(e) => setSelId(Number(e.target.value))} aria-label="Assistant">
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        ) : agent?.name}
      </ToolbarTitle>
      <Button variant="ghost" size="sm" onClick={() => setPractice(true)}><Phone className="size-3.5" /> Practise a call</Button>
      <DropdownMenu>
        <Tooltip content="More"><DropdownMenuTrigger asChild><button type="button" className="btn-subtle btn-sm w-8 px-0" aria-label="More"><MoreHorizontal className="size-4" /></button></DropdownMenuTrigger></Tooltip>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setDial("")}><Phone className="size-4" /> Call a number now</DropdownMenuItem>
          {agent?.enabled && <DropdownMenuItem onSelect={() => setEnabled(false)}>Turn call-backs off</DropdownMenuItem>}
          <DropdownMenuItem onSelect={() => setView("prompt")}><Plus className="size-4" /> Write it again from one line</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {agent && !agent.enabled && <Button variant="accent" size="sm" busy={switching} onClick={() => setEnabled(true)}>Turn on</Button>}
    </>
  );

  return (
    <>
      <PageHeader title="Calls" />
      <ModuleFrame toolbar={toolbar} panel={
        <ChangesPanel kind="calls" open={panelOpen} onToggle={togglePanel} versions={versions} loading={vLoading} onSend={agent ? change : null} sending={busy}
          placeholder="Change anything: “ask for their budget”, “speak Hindi first”" onRestore={restore} onCompare={compare} />
      }>
        {agent && (
          <div className="max-w-2xl">
            <CallsPaused />
            <IncomingCalls phoneLine={phoneLine} />
            {!phoneLine && (
              <p className="mb-6 text-sm text-muted">
                <span className="mr-2 inline-block size-1.5 rounded-full bg-warm align-middle" aria-hidden />
                Real calls go out once your phone line is connected. Until then, practise in the browser.{" "}
                <Link to="/app/settings?tab=integrations&connect=twilio&back=/app/calls" className="font-medium text-brand hover:underline">Connect a phone line</Link>
              </p>
            )}
            <dl className="mb-6 grid grid-cols-[8rem_1fr] items-center gap-y-1 text-sm">
              <dt className="text-muted">Speaks</dt>
              <dd>
                <select className="rounded-md bg-transparent px-2 py-1 text-strong hover:bg-surface-2" value={agent.language} aria-label="Language"
                  onChange={(e) => save({ language: e.target.value })}>
                  {Object.entries(languages).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  {!languages[agent.language] && <option value={agent.language}>{agent.language}</option>}
                </select>
                <span className="text-xs text-muted">and switches to the caller's language</span>
              </dd>
              <dt className="text-muted">Voice</dt>
              <dd className="py-1"><VoicePicker agent={agent} onPicked={(a) => setAgents((all) => all.map((x) => (x.id === a.id ? a : x)))} /></dd>
              <dt className="text-muted">Hands over to</dt>
              <dd><EditLine label="Phone number to hand over to" value={agent.handoff_number} onSave={(v) => save({ handoff_number: v })} /></dd>
            </dl>

            <h2 className="mb-1 text-xs font-medium text-muted">The calls</h2>
            <p className="mb-3 text-sm text-muted">The assistant picks the right one for each call by itself.</p>
            <CallTypes agent={agent} save={save} />

            <h2 className="mb-2 mt-8 text-xs font-medium text-muted">How it talks</h2>
            <EditLine label="How it talks" value={agent.instructions} multiline onSave={(v) => save({ instructions: v })} className="text-sm text-ink" />

            <h2 className="mb-1 mt-10 text-xs font-medium text-muted">Recent calls</h2>
            {mine.length === 0 ? <p className="text-sm text-muted">No calls yet. Practise one to hear how it sounds.</p> : (
              <ul className="border-t border-line text-sm">
                {mine.slice(0, 20).map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => setViewCall(c)} className="flex w-full items-center gap-3 border-b border-line py-2.5 text-left hover:bg-surface-2/60">
                      <span className="min-w-0 flex-1 truncate">
                        <span className="text-strong">{c.to_number || "Practice call"}</span>
                        {callHeadline(c) && <span className="text-muted"> · {callHeadline(c)}</span>}
                      </span>
                      <span className="text-xs text-muted">{STATUS[c.status] || c.status}</span>
                      <span className="w-16 text-right text-xs tabular-nums text-muted">{timeAgo(c.created_at)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </ModuleFrame>
      <CompareText open={!!comparing} onClose={() => setComparing(null)} title={comparing ? `v${comparing.v.number} and now` : ""}
        before={plain(comparing?.before)} after={plain(agent)} />
      <Modal open={practice} onClose={() => setPractice(false)} title="Practise a call" wide>
        {agent && practice && <TestCall agent={agent} onEnded={reloadCalls} />}
      </Modal>
      <Modal open={dial !== null} onClose={() => setDial(null)} title="Call a number now">
        <form className="space-y-4" onSubmit={async (e) => {
          e.preventDefault();
          try {
            const c = await post(`/api/voice/agents/${agent.id}/dial`, { to: dial });
            reloadCalls(); setDial(null);
            toast(c?.scheduled_for ? "Outside calling hours. It goes out at 9 am their time." : "Calling…");
          } catch (err) { toast.error(err.message); }
        }}>
          <p className="text-sm text-muted">Calls only go out 9 am to 9 pm in the other person's time.</p>
          <Field label="Phone number with country code"><input className="input" type="tel" inputMode="tel" value={dial || ""} onChange={(e) => setDial(e.target.value)} placeholder="+919876543210" required /></Field>
          <Button type="submit" variant="ghost">Call now</Button>
        </form>
      </Modal>
      <Modal open={!!viewCall} onClose={() => setViewCall(null)} title="Call">
        {viewCall && (
          <div>
            <CallNotes notes={viewCall.notes} transcript={viewCall.transcript} onWhatsApp={viewCall.lead_id ? () => navigate(`/app/leads?lead=${viewCall.lead_id}&reply=1`) : undefined} />
          </div>
        )}
      </Modal>
    </>
  );
}
