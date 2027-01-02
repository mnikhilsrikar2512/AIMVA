// Landing page, dark direction. Order picked by the owner 2026-12-27: promise and proof, what happens next, three steps,
// samples, you stay in control, price and questions.
// - AuroraBackdrop: ONE fixed light-field behind the whole page, so there are no seams or gaps between sections.
//   Its colour drifts with page scroll (cyan at the top, marigold near the end).
// - Hero: the promise beside its proof, one short message turning into a page and an ad.
// - Steps: the mascot over one large vortex of light, which a moving mouse stirs.
import { Suspense, lazy, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { MascotSpot } from "./MascotGuide";
import { SAMPLES, sampleImg } from "./samples";
import { Heading, signupHref } from "./Site";
import { afterFirstPaint } from "./later";

const AuroraScene = lazy(() => afterFirstPaint(() => import("./Scenes3D").then((m) => ({ default: m.AuroraBackdrop }))));
const StoryParticles = lazy(() => afterFirstPaint(() => import("./Scenes3D").then((m) => ({ default: m.StoryParticles }))));

/** The light behind the page; the plain dark page shows until it arrives. */
export const AuroraBackdrop = () => (
  <Suspense fallback={<div aria-hidden className="pointer-events-none fixed inset-0 -z-10 bg-[#03060b]" />}><AuroraScene /></Suspense>
);

/* ---------------- Hero ---------------- */
const small = () => window.innerWidth < 640;

export function StartButton({ user }) {
  return (
    <Link to={user ? "/app" : signupHref("home")} className="mk-go inline-flex h-12 items-center justify-center gap-2 rounded-full bg-[#F4A21C] px-7 text-body-lg font-semibold text-[#1d1100] shadow-[0_0_40px_-6px_rgba(244,162,28,.75)] transition-colors hover:bg-[#ffb751]">
      {user ? "Open app" : "Start free"} <ArrowRight className="size-4" />
    </Link>
  );
}

/** One message in, a page and an ad out. The page is the real dental sample; the words are its own brief. */
function Proof() {
  const s = SAMPLES.find((x) => x.key === "dental");
  return (
    <div className="relative mx-auto w-full max-w-[620px]">
      <div className="fx-rise ml-auto w-[88%] max-w-[430px] rounded-2xl rounded-tr-md bg-[#005c4b] px-4 py-3 text-left text-[#e9edef]" style={{ animationDelay: "300ms" }}>
        <p className="text-xs font-semibold text-[#9ff5e8]">What the owner typed</p>
        <p className="mt-1 text-body-sm leading-relaxed sm:text-body-lg">Smile Studio Dental, Jubilee Hills. Cleaning, braces, root canal. Children are welcome here. Open 9 am to 7 pm.</p>
      </div>
      <div className="relative mt-4 pb-[16%] sm:mt-5 sm:pb-[13%]">
        <figure className="fx-rise overflow-hidden rounded-xl bg-white shadow-[0_40px_80px_-30px_rgb(0_0_0/.9)] ring-1 ring-white/15" style={{ animationDelay: "900ms" }}>
          <figcaption className="bg-[#0a1220] px-4 py-2 text-xs font-medium text-white/80">The page AIMVA made</figcaption>
          <img src={sampleImg(s.key, "d")} alt="A dental clinic's page: a photo of the clinic, its services and an Ask for an appointment button" width="960" height="600" fetchpriority="high" className="block w-full" />
        </figure>
        <figure className="fx-rise absolute bottom-0 right-[3%] w-[42%] max-w-[230px] overflow-hidden rounded-xl bg-white text-[#0f282f] shadow-[0_30px_60px_-20px_rgb(0_0_0/.9)] ring-1 ring-black/10 sm:right-[-3%]" style={{ animationDelay: "1500ms" }}>
          <figcaption className="bg-[#0a1220] px-3 py-1.5 text-xs font-medium text-white/80">The ad AIMVA drafted</figcaption>
          <p className="px-3 py-2 text-xs"><b className="font-semibold">{s.business}</b><span className="block text-[#5b6b70]">Sponsored</span></p>
          <img src="/samples/app-ad.webp" alt="A dentist with a smiling child" width="460" height="343" className="block w-full" />
          <p className="px-3 py-2.5 text-xs font-semibold sm:text-body-sm">Children are welcome here</p>
        </figure>
        <div className="absolute bottom-[-4%] left-[2%] sm:bottom-[-5%] sm:left-[-9%]"><MascotSpot mood="hello" size={small() ? 100 : 165} /></div>
      </div>
      <p className="mt-3 text-right text-xs text-white/60">Example business</p>
    </div>
  );
}

export function Hero({ user }) {
  return (
    <section id="hero" className="relative isolate -mt-14 sm:-mt-16">
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 pb-10 pt-[88px] sm:px-6 lg:min-h-[100svh] lg:grid-cols-[1fr_1.08fr] lg:gap-14 lg:pb-8">
        <div>
          <p className="fx-in text-sm font-semibold text-warm">Free during early access</p>
          <h1 className="mt-4 text-[clamp(40px,min(5.4vw,10svh),76px)] font-semibold leading-[1] tracking-[-0.045em] text-balance text-white">
            Your page, your ads, <span className="fx-grad">every lead answered.</span>
          </h1>
          <p className="mt-5 max-w-lg text-base leading-relaxed text-white/80 sm:text-title">
            Tell AIMVA about your business in a line or two. It writes your page and ads, then replies to every lead on WhatsApp within seconds, in their own language.
          </p>
          <div className="mt-7 flex flex-col gap-3 sm:flex-row">
            <StartButton user={user} />
            <a href="#how" className="inline-flex h-12 items-center justify-center rounded-full border border-white/15 bg-white/[.07] px-6 text-body-lg text-white/85 transition-colors hover:bg-white/10">See what happens next</a>
          </div>
        </div>
        <Proof />
      </div>
    </section>
  );
}

/* ---------------- Three steps, beside the four stories in particles ---------------- */
// The earlier scrolling story's four shapes, dots and colours as they were (owner 2026-12-27: "exactly like the old version"):
// a message, AIMVA thinking, a call, a rupee, each with its line. They now change by themselves, with no swirl, and a mouse
// pushes the dots the way it moves; they come back once it is out. Mouse only ("no touching just hovering").
const STORIES = [
  ["A lead messages you.", "hello", "9:02 pm"], ["AIMVA answers in their language.", "thinking", "Seconds later"],
  ["Then it calls back.", "calling", "Two minutes later"], ["They walk in. You close.", "cheer", "Saturday"],
];
const STEPS = [
  ["Tell AIMVA about your business", "Type a line or two, or share your website or a brochure."],
  ["Check what it made", "Your page and ads are ready to read. Change any word or picture before they go live."],
  ["Get leads", "Each enquiry is answered in seconds, and you see who is ready to buy."],
];

export function Steps() {
  const [story, setStory] = useState(0);
  return (
    <section id="steps" className="mk-fit">
      <div className="mx-auto mk-fit-in grid max-w-6xl items-center gap-6 px-4 sm:px-6 md:grid-cols-2 md:gap-10">
        <div>
          <Heading label="How you start" title="Three steps, no developer needed." />
          <ol className="mk-gap space-y-[clamp(18px,3.6svh,34px)]">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="flex gap-4">
                <span aria-hidden className="w-8 shrink-0 text-[32px] font-semibold leading-none tracking-tight text-brand">{i + 1}</span>
                <span>
                  <span className="block text-title font-semibold text-strong">{title}</span>
                  <span className="mt-1 block text-body-lg leading-relaxed text-muted">{text}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
        <div className="relative order-first h-[360px] md:order-none md:h-[min(74svh,680px)]">
          <div aria-hidden className="absolute -inset-x-[25%] inset-y-0 bg-[radial-gradient(closest-side,rgba(15,181,174,.16),transparent)]" />
          <Suspense fallback={null}><StoryParticles onStory={setStory} /></Suspense>
          <div aria-hidden className="absolute inset-x-0 bottom-0 flex items-center justify-center gap-1">
            <MascotSpot mood={STORIES[story][1]} size={small() ? 84 : 120} />
            <p key={story} className="fx-in ml-7 w-[13rem] text-body-lg font-medium text-white/85 sm:text-title">
              <span className="mb-1 block text-xs text-brand">{STORIES[story][2]}</span>{STORIES[story][0]}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
