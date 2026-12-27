// Home: promise and proof, what happens next, three steps, samples, you stay in control, price and questions.
import { useRef } from "react";
import { MotionConfig, motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import { Link } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import { MascotGuide, MascotSpot } from "../components/marketing/MascotGuide";
import { Heading, MarketingLayout, useSeo } from "../components/marketing/Site";
import { useAuth } from "../lib/auth";
import { AuroraBackdrop, Hero, StartButton, Steps } from "../components/marketing/Futuristic";
import ReplyScene from "../components/marketing/ReplyScene";
import SampleGallery from "../components/marketing/SampleGallery";

const FAQ = [
  ["Do I need API keys or a developer?", "No. Pages, pictures, practice calls and analytics work from the first minute on AIMVA's built-in AI. Sending WhatsApp messages and placing real phone calls need your own WhatsApp Business and phone numbers; connect them, and your ad accounts, whenever you're ready."],
  ["Which languages does AIMVA reply in?", "WhatsApp replies go back in whatever Indian language the lead writes in, in its own script, or in English letters if that is how they typed it. Practice calls in your browser use the voices your browser has. Real phone call-backs are in English for now, with more Indian languages on the way."],
  ["Can I use my own domain?", "Yes. Publish on AIMVA, point your own domain at it, or use your own hosting."],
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
    <div className="divide-y divide-line border-y border-line">
      {FAQ.map(([q, a]) => (
        <details key={q} className="mk-faq group py-1">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-title font-medium text-strong [&::-webkit-details-marker]:hidden">
            {q}<ChevronDown className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
          </summary>
          <p className="max-w-2xl pb-5 text-body-lg leading-relaxed text-muted">{a}</p>
        </details>
      ))}
    </div>
  );
}

/** A photograph of AIMVA's own screen, filled with sample leads. */
function Screen({ name, w, h, alt, className = "" }) {
  return <img src={`/samples/app-${name}.webp`} width={w} height={h} alt={alt} loading="lazy" decoding="async" className={`block h-auto w-full rounded-xl ring-1 ring-white/15 ${className}`} />;
}

const Point = ({ title, children }) => (
  <>
    <h3 className="text-title font-semibold text-strong">{title}</h3>
    <p className="mt-1 text-body-sm leading-relaxed text-muted">{children}</p>
  </>
);

export default function Landing() {
  useSeo(null, "AIMVA writes your landing page and ad drafts, welcomes every new lead on WhatsApp in seconds, calls them back with an AI assistant, and shows what's working. Free while in early access.");
  const { user } = useAuth();
  return (
    <MotionConfig reducedMotion="user">
      <MarketingLayout from="home" dark>
        <MascotGuide>
        <AuroraBackdrop />
        <Hero user={user} />

        {/* What happens next: one lead, from the first message to the booked visit */}
        <section id="how" className="mk-fit">
          <Scene>
          <div className="mx-auto mk-fit-in max-w-6xl px-4 sm:px-6">
            <Heading wide label="What happens next" title="Someone asks. AIMVA answers and books the visit." />
            <ol className="mk-gap grid gap-10 md:grid-cols-2 md:gap-8 lg:grid-cols-3 lg:gap-10">
              <li>
                <Point title="It replies in their language">Within seconds, day or night. Pick a letter to see another language.</Point>
                <div className="mt-4"><ReplyScene /></div>
              </li>
              <li>
                <Point title="The lead gets a colour">Green is ready, yellow is interested, orange is not sure yet.</Point>
                <Screen name="leads" w={882} h={976} className="mt-4" alt="AIMVA's leads list: Lakshmi is green, Ready, booked a visit. Priya is yellow, Interested." />
              </li>
              <li className="md:max-lg:col-span-2 md:max-lg:grid md:max-lg:grid-cols-2 md:max-lg:items-center md:max-lg:gap-8">
                <div>
                <Point title="The visit is booked">On WhatsApp or on a call back, and only at times you've opened.</Point>
                <Screen name="booking" w={882} h={180} className="mt-4" alt="AIMVA's calendar: Saturday 2 January, 11:00 am, Lakshmi, booked on WhatsApp, free check-up" />
                </div>
                <div className="mt-4 flex justify-center"><MascotSpot mood="calling" size={180} label="AIMVA's assistant on a call" /></div>
              </li>
            </ol>
            <p className="mt-4 text-xs text-muted">AIMVA's own screens, with example leads.</p>
          </div>
          </Scene>
        </section>

        <Steps />

        {/* Samples: whole pages, by kind of business */}
        <section id="samples" className="mk-fit">
          <Scene>
          <div className="mx-auto mk-fit-in max-w-6xl px-4 sm:px-6">
            <Heading wide label="Made with AIMVA" title="Find your kind of business."
              sub="Each page came from a short brief, on AIMVA's photos or your own." />
          </div>
          <SampleGallery />
          </Scene>
        </section>

        {/* You stay in control */}
        <section id="control" className="mk-fit">
          <Scene>
          <div className="mx-auto mk-fit-in max-w-6xl px-4 sm:px-6">
            <Heading wide label="You stay in control" title="Nothing is spent until you say so." />
            <div className="mk-gap grid items-start gap-12 md:grid-cols-2 md:gap-10 lg:gap-16">
              <div>
                <Point title="You launch every ad yourself">You see the full daily cost first. Meta bills you directly, and you can pause any time.</Point>
                <Screen name="launch" w={1008} h={678} className="mt-5" alt="AIMVA's launch box: ad spend 300 rupees a day, GST 54, charged by Meta 354 a day, with the buttons Not now and Spend 354 a day" />
              </div>
              <div>
                <Point title="Fake leads don't count">AIMVA sets them aside and leaves them out of your totals. If it's wrong, one press brings a lead back.</Point>
                <Screen name="fakes" w={882} h={512} className="mt-5" alt="AIMVA's fake leads list: a lead whose number can't be real, with a Not fake button. 4 leads, 2 fake, not counted." />
              </div>
            </div>
            <p className="mt-4 text-xs text-muted">AIMVA's own screens, with example numbers and leads.</p>
          </div>
          </Scene>
        </section>

        {/* Price, questions and start, together */}
        <section id="faq" className="mk-fit">
          <div className="mx-auto mk-fit-in grid max-w-6xl items-center gap-12 px-4 sm:px-6 md:grid-cols-[1fr_1.15fr] md:gap-16">
            <div>
              <MascotSpot mood="happy" size={150} className="-ml-4 sm:-ml-6" />
              <Heading label="Price" title="Free while AIMVA is in early access." />
              <p className="mt-4 text-body-lg leading-relaxed text-muted">No card needed. After that, plans start at ₹1,999 a month, and we'll tell you at least 30 days before anything changes. <Link to="/pricing" className="font-semibold text-brand hover:underline">See the plans</Link></p>
              <div className="mt-7"><StartButton user={user} /></div>
            </div>
            <div>
              <h2 className="mb-4 text-title font-semibold text-strong">Common questions</h2>
              <Faq />
            </div>
          </div>
        </section>
        </MascotGuide>
      </MarketingLayout>
    </MotionConfig>
  );
}
