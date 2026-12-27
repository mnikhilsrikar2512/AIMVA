// The reply moment: a lead writes in their own language and the WhatsApp hello comes back in the same one.
// Owner 2026-11-24: never single out particular languages, because AIMVA replies in any Indian language. So there are
// no language names here: the switcher shows each script's first letter, and the reply only says it went back in the same
// language. It stays on the first example, because the lead and the booking beside it are that same person.
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useInView } from "framer-motion";
import { ease } from "../Motion";
import { prefersReducedMotion } from "./device";
import { cx } from "./Site";

// Example conversations (names and business are examples). Same question every time, so the point is the language,
// not the content. Translations are Claude's: they need a native speaker's check before launch.
const TALK = [
  { code: "te", glyph: "త", lang: "te", who: "Lakshmi",
    lead: "శనివారం ఉచిత చెకప్ దొరుకుతుందా?",
    reply: "తప్పకుండా! శనివారం ఉదయం 11 గంటలకా, సాయంత్రం 4 గంటలకా?" },
  { code: "ta", glyph: "த", lang: "ta", who: "Karthik",
    lead: "சனிக்கிழமை இலவச பரிசோதனை கிடைக்குமா?",
    reply: "நிச்சயமாக! சனிக்கிழமை காலை 11 மணியா, மாலை 4 மணியா?" },
  { code: "hi", glyph: "ह", lang: "hi", who: "Priya",
    lead: "क्या शनिवार को फ्री चेक-अप मिल सकता है?",
    reply: "बिल्कुल! शनिवार सुबह 11 बजे या शाम 4 बजे?" },
  { code: "kn", glyph: "ಕ", lang: "kn", who: "Shreya",
    lead: "ಶನಿವಾರ ಉಚಿತ ತಪಾಸಣೆ ಸಿಗುತ್ತದೆಯೇ?",
    reply: "ಖಂಡಿತ! ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 11 ಗಂಟೆಗೆ ಅಥವಾ ಸಂಜೆ 4 ಗಂಟೆಗೆ?" },
  { code: "hl", glyph: "Aa", lang: "hi-Latn", who: "Rahul",
    lead: "Saturday ko free check-up mil jayega?",
    reply: "Haan bilkul! Saturday 11 baje ya shaam 4 baje?" },
  { code: "bn", glyph: "ব", lang: "bn", who: "Ananya",
    lead: "শনিবার কি ফ্রি চেক-আপ পাওয়া যাবে?",
    reply: "অবশ্যই! শনিবার সকাল ১১টা নাকি বিকেল ৪টা?" },
  { code: "ml", glyph: "മ", lang: "ml", who: "Anjali",
    lead: "ശനിയാഴ്ച സൗജന്യ പരിശോധന കിട്ടുമോ?",
    reply: "തീർച്ചയായും! ശനിയാഴ്ച രാവിലെ 11 മണിക്കോ വൈകിട്ട് 4 മണിക്കോ?" },
  { code: "mr", glyph: "म", lang: "mr", who: "Sneha",
    lead: "शनिवारी मोफत तपासणी मिळेल का?",
    reply: "नक्की! शनिवारी सकाळी 11 वाजता की संध्याकाळी 4 वाजता?" },
  { code: "gu", glyph: "ગ", lang: "gu", who: "Riya",
    lead: "શનિવારે ફ્રી ચેક-અપ મળશે?",
    reply: "ચોક્કસ! શનિવારે સવારે 11 વાગ્યે કે સાંજે 4 વાગ્યે?" },
];

export default function ReplyScene() {
  const ref = useRef(null);
  const visible = useInView(ref, { amount: 0.35, once: true });
  const [still] = useState(prefersReducedMotion);
  const [i, setI] = useState(0);
  const [typing, setTyping] = useState(false);
  const [picked, setPicked] = useState(false);
  const t = TALK[i];

  // The lead's message lands, the reply "types" for a moment, then arrives in the same language.
  useEffect(() => {
    if (still || !visible) return undefined;
    setTyping(true);
    const a = setTimeout(() => setTyping(false), 1300);
    return () => clearTimeout(a);
  }, [i, still, visible]);

  return (
    <div ref={ref} className="h-full">
      <div className="mk-wa h-full rounded-2xl p-3 sm:p-4" style={{ background: "linear-gradient(180deg, #e9eeeb, #e2ebe6)" }} aria-live={picked ? "polite" : "off"}>
        <div className="flex flex-col gap-2 pb-3">
          <p className="whitespace-nowrap text-center text-xs text-muted">Example conversation</p>
          {/* One letter from each script: shows the range without naming a language. Tap to pick one. */}
          <div className="flex justify-between gap-0.5" role="group" aria-label="Example conversations">
            {TALK.map((x, n) => (
              <button key={x.code} type="button" lang={x.lang} aria-pressed={n === i} aria-label={`Example ${n + 1} of ${TALK.length}`} onClick={() => { setPicked(true); setI(n); }}
                className={cx("relative grid h-7 min-w-7 place-items-center rounded-full px-1 text-body-sm font-medium leading-none transition-colors",
                  n === i ? "text-white [.mk-dark_&]:text-[#03060b]" : "text-muted hover:text-strong")}>
                {n === i && <motion.span layoutId="reply-pill" className="absolute inset-0 rounded-full bg-strong" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                <span className="relative">{x.glyph}</span>
              </button>
            ))}
          </div>
        </div>
        {/* Every example stacked invisibly in the same cell, so the box is always as tall as the longest one and
            nothing below it jumps when the example or the typing dots change (owner's Safari recording 2026-11-23). */}
        <div className="grid [&>*]:[grid-area:1/1]">
        {TALK.map((x) => (
          <div key={x.code} aria-hidden lang={x.lang} className="invisible space-y-2">
            <p className="mr-10 w-fit px-3.5 py-2.5 text-body-lg leading-relaxed"><span className="block text-xs">{x.who}</span>{x.lead}</p>
            <div className="ml-10 px-3.5 py-2.5 text-body-lg leading-relaxed">{x.reply}<span className="mt-1 flex h-3 text-xs">Same language · 6 s</span></div>
          </div>
        ))}
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={t.code} lang={t.lang} initial={still ? false : { opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.15 } }} className="space-y-2">
            <motion.p initial={still ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease }}
              className="mk-wa-in mr-10 w-fit rounded-2xl rounded-tl-md bg-surface px-3.5 py-2.5 text-body-lg leading-relaxed text-strong shadow-[var(--shadow-soft)]">
              <span className="block text-xs font-semibold text-warm" lang="en">{t.who}</span>{t.lead}
            </motion.p>
            {typing && !still ? (
              <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mk-wa-out ml-auto flex w-fit gap-1 rounded-2xl rounded-tr-md bg-[#d7f2e3] px-4 py-3.5" aria-label="Replying">
                {[0, 1, 2].map((d) => <span key={d} className="size-1.5 rounded-full bg-brand" style={{ animation: `mk-type 1s ${d * 0.15}s infinite` }} />)}
              </motion.p>
            ) : (
              <motion.div initial={still ? false : { opacity: 0, y: 10, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ type: "spring", stiffness: 300, damping: 26 }}
                className="mk-wa-out ml-10 rounded-2xl rounded-tr-md bg-[#d7f2e3] px-3.5 py-2.5 text-body-lg leading-relaxed text-strong">
                {t.reply}
                <span className="mt-1 flex items-center justify-end gap-1 text-xs text-muted" lang="en">Same language · 6 s
                  <svg viewBox="0 0 18 12" className="h-3 w-4 text-[#34b7f1]" aria-hidden><path d="M1 6.5 4.5 10 11 2M7 9l1 1 6.5-8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
                </span>
              </motion.div>
            )}
          </motion.div>
        </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
