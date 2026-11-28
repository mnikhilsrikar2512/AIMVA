// Home: one promise, how it works, what's inside, who it's for, questions. Each section says something new.
import { useEffect, useRef, useState } from "react";
import { MotionConfig, motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronDown } from "lucide-react";
import { MascotGuide } from "../components/marketing/MascotGuide";
import { Heading, MarketingLayout, cx, signupHref, useSeo } from "../components/marketing/Site";
import { USE_CASES } from "../components/marketing/useCases";
import { useAuth } from "../lib/auth";
import { LanguageStrip } from "../components/marketing/SkyHero";
import { AuroraBackdrop, AuroraFinale, AuroraHero, FeatureHub, SignalStory } from "../components/marketing/Futuristic";
import ReplyScene from "../components/marketing/ReplyScene";
import SampleGallery from "../components/marketing/SampleGallery";


const FAQ = [
  ["How much does it cost?", "Nothing while AIMVA is in early access. After that, plans start at ₹1,999 a month (see Pricing), and we'll tell you at least 30 days before anything changes."],
  ["Do I need API keys or a developer?", "No. Pages, pictures, practice calls and analytics work from the first minute on AIMVA's built-in AI. Sending WhatsApp messages and placing real phone calls need your own WhatsApp Business and Twilio numbers; connect them, and your ad accounts, whenever you're ready."],
  ["Which languages does AIMVA reply in?", "WhatsApp replies go back in whatever Indian language the lead writes in, in its own script, or in English letters if that is how they typed it. Practice calls in your browser use the voices your browser has. Real phone call-backs are in English for now, with more Indian languages on the way."],
  ["Can I use my own domain?", "Yes. Publish on AIMVA, point your own domain at it, or deploy to Netlify or Vercel."],
  ["Where do my leads go?", "Into Leads, in your account. You can download them as Excel, CSV or a PDF report at any time, or sync them to Google Sheets or OneDrive."],
];

/** Each section plays in as you scroll to it: it rises and fades in with your scroll. Only transform and opacity move
 * (no blur or scale on a whole section), so the browser can hand it to the graphics card and it stays smooth. */
function Scene({ children }) {
  const ref = useRef(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "start 0.8"] });
  const y = useTransform(scrollYProgress, [0, 1], [32, 0]);
  const opacity = useTransform(scrollYProgress, [0, 0.7], [0, 1]);
  if (reduce) return <div ref={ref}>{children}</div>;
  return <motion.div ref={ref} style={{ y, opacity }}>{children}</motion.div>;
}

function Faq() {
  return (
    <div className="mt-10 divide-y divide-line border-y border-line">
      {FAQ.map(([q, a]) => (
        <details key={q} className="mk-faq group py-1">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-[17px] font-medium text-strong [&::-webkit-details-marker]:hidden">
            {q}<ChevronDown className="size-5 shrink-0 text-faint transition group-open:rotate-180" />
          </summary>
          <p className="max-w-2xl pb-5 text-[15px] leading-relaxed text-muted">{a}</p>
        </details>
      ))}
    </div>
  );
}

export default function Landing() {
  useSeo(null, "AIMVA writes your landing page and ad drafts, welcomes every new lead on WhatsApp in seconds, calls them back with an AI assistant, and shows what's working. Free while in early access.");
  const { user } = useAuth();
  return (
    <MotionConfig reducedMotion="user">
      <MarketingLayout from="home" dark>
        <MascotGuide>
        <AuroraBackdrop />
        <AuroraHero user={user} />
        <LanguageStrip />

        {/* How it works: one lead's story, told by the particles as you scroll */}
        <SignalStory user={user} />

        {/* The reply: the lead's language in, the same language out */}
        <section id="reply" className="scroll-mt-20">
          <Scene>
          <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16 lg:py-20">
            <Heading label="While you're busy" title="A WhatsApp hello in their language, within seconds."
              sub="Whatever Indian language a lead writes in, or a mix of it with English, the hello goes back in the same one. Then your AI assistant calls them back." />
            <ReplyScene />
          </div>
          </Scene>
        </section>

        {/* What's inside: six tools wired into one lead */}
        <FeatureHub />

        {/* Made with AIMVA: the sample pages, pictures included, as phones on a rail */}
        <section id="samples" className="scroll-mt-20">
          <Scene>
          <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16 lg:py-20">
            <Heading label="Made with AIMVA" title="Pages and pictures it made from a short brief."
              sub="Six sample businesses, one short brief each. Every page gets a design made for its trade, and AIMVA's picture tool made the photos. Open one to scroll the real page; its form is switched off." />
            <SampleGallery />
          </div>
          </Scene>
        </section>

        {/* Who it's for: a teaser, the detail lives on /use-cases */}
        <section id="who">
          <Scene>
          <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16 lg:py-20">
            <Heading label="Who it's for" title="Built for people who'd rather be doing the work." />
            <ul className="mt-8 grid gap-x-12 gap-y-6 sm:mt-12 md:grid-cols-2 md:gap-y-0">
              {USE_CASES.map((u) => (
                <li key={u.slug} className="border-t border-line-strong pt-5">
                  <Link to={`/use-cases/${u.slug}`} className="group block">
                    <p className="font-semibold text-strong">{u.short}</p>
                    <p className="mt-2 text-[15px] leading-relaxed text-muted">{u.lede}</p>
                    <span className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-warm">How AIMVA helps <ArrowRight className="size-4 transition group-hover:translate-x-0.5" /></span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
          </Scene>
        </section>

        {/* Questions */}
        <section id="faq" className="scroll-mt-20">
          <Scene>
          <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 sm:py-16 lg:py-20">
            <div className="flex items-end justify-between gap-6">
              <Heading label="Questions" title="Good to know." />
            </div>
            <Faq />
          </div>
          </Scene>
        </section>

        <AuroraFinale user={user} />
        </MascotGuide>
      </MarketingLayout>
    </MotionConfig>
  );
}
