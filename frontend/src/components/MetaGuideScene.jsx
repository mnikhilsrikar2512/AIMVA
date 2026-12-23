import { AtSign, ChevronDown, CircleUserRound, Flag, Lock, Menu, Pointer, Search, Smartphone } from "lucide-react";
import { cx } from "./ui";

const Bar = ({ w = "w-24", className }) => <span className={cx("block h-2 rounded-full bg-line-strong", w, className)} />;
const Dot = ({ className }) => <span className={cx("block shrink-0 rounded-full bg-line-strong", className || "size-8")} />;

/** The one thing to tap: the only colour in the drawing, with a finger on it. */
function Target({ children, className, finger = "-bottom-4 right-2" }) {
  return (
    <span className={cx("relative flex items-center gap-2 rounded-lg bg-accent-soft font-semibold text-strong ring-2 ring-brand", className)}>
      {children}
      <Pointer className={cx("absolute size-6 fill-surface text-brand", finger)} />
    </span>
  );
}

const CORNER = { "top-left": "left-3 top-3", "top-right": "right-3 top-3", "bottom-left": "bottom-3 left-3", "bottom-right": "bottom-3 right-3" };
const Feed = () => (
  <div className="space-y-4 px-4">
    {[0, 1].map((i) => <div key={i} className="space-y-2"><div className="flex items-center gap-2"><Dot /><Bar w="w-20" /></div><span className="block h-20 rounded-lg bg-surface-2" /></div>)}
  </div>
);
const Rows = ({ n }) => Array.from({ length: n }, (_, i) => <div key={i} className="flex items-center gap-3 px-3 py-2.5"><Dot className="size-5" /><Bar w={i % 2 ? "w-20" : "w-28"} /></div>);
const Title = ({ children }) => children ? <p className="px-4 pb-2 text-sm font-semibold text-strong">{children}</p> : null;
const Bottom = ({ cta, target }) => !cta ? null : (
  <div className="mt-auto px-4 pb-7">
    {target ? <Target className="justify-center px-3 py-2.5 text-sm">{cta}</Target>
      : <span className="block rounded-lg bg-surface-2 px-3 py-2.5 text-center text-sm font-medium text-muted">{cta}</span>}
  </div>
);

function Screen({ kind, label, mine, screen, at, title, cta, options, list }) {
  const word = label || mine;
  if (screen === "apps") {
    return (
      <div className="mx-auto grid grid-cols-3 gap-x-4 gap-y-5 pt-4">
        {Array.from({ length: 9 }, (_, i) => i === 4
          ? <span key={i} className="relative grid justify-items-center gap-1.5"><Target finger="-right-3 -top-3" className="size-12 justify-center text-h2">{word[0]}</Target><span className="text-xs font-semibold text-strong">{word}</span></span>
          : <span key={i} className="grid justify-items-center gap-2"><span className="size-12 rounded-xl bg-surface-2" /><Bar w="w-8" /></span>)}
      </div>
    );
  }
  if (screen === "corner") {
    const Icon = kind === "profile" ? CircleUserRound : Menu, below = at.startsWith("top"), bare = kind === "menu" && at === "top-right";  // Instagram shows only the three lines there
    return (
      <>
        <div className="pt-16"><Feed /></div>
        <span className={cx("absolute", CORNER[at])}>
          <Target finger={below ? undefined : "-top-4 right-6"} className="px-2.5 py-2 text-sm">{at.endsWith("left") && <Icon className="size-5 shrink-0" />}{!bare && <span className="max-w-36 truncate">{word}</span>}{at.endsWith("right") && <Icon className="size-5 shrink-0" />}</Target>
        </span>
        <span aria-hidden className={cx("absolute inset-x-0 h-px bg-line", below ? "top-14" : "bottom-14")} />
      </>
    );
  }
  if (screen === "top") {
    return <><div className="flex items-center gap-3 px-4 pb-6"><Target className="px-3 py-1.5 text-sm">{word}</Target><Search className="ml-auto size-5 text-muted" /></div><Title>{title}</Title><Rows n={4} /></>;
  }
  if (screen === "list") {
    const Icon = { flag: Flag, switch: ChevronDown }[kind];
    return (
      <>
        <Title>{title}</Title>
        {kind !== "switch" && <Rows n={2} />}
        <div className="px-3 py-1"><Target className="px-3 py-2.5 text-sm">{Icon ? <Icon className="size-5 shrink-0" /> : <Dot className="size-5" />}<span className="min-w-0 flex-1">{word}</span></Target></div>
        <div className="pt-4"><Rows n={kind === "switch" ? 4 : 3} /></div>
      </>
    );
  }
  if (screen === "address") {
    return <div className="grid h-full place-items-center px-6"><Target className="w-full max-w-64 px-4 py-3 text-sm"><Lock className="size-4 shrink-0" />{word}</Target></div>;
  }
  if (screen === "form") {
    return (
      <>
        <div className="space-y-4 px-4 pt-2">
          <Bar w="w-32" />
          <Target className="items-start px-3 py-2.5"><span className="min-w-0"><span className="block text-xs font-normal text-muted">{label}</span><span className="line-clamp-3 min-h-5 break-words text-sm">{mine}</span></span></Target>
          {list && <p className="rounded-lg px-3 py-2 text-sm font-medium text-strong ring-1 ring-line">{mine}</p>}
        </div>
        <Bottom cta={cta} />
      </>
    );
  }
  if (screen === "choice") {
    return (
      <>
        <div className="space-y-5 px-4 pt-4">
          {options.map((o, i) => o === label
            ? <Target key={o} className="px-3 py-3 text-sm"><span className="size-4 shrink-0 rounded-full border-4 border-brand bg-surface" />{o}</Target>
            : <span key={i} className="flex items-center gap-2 rounded-lg px-3 py-3 text-sm text-muted ring-1 ring-line"><span className="size-4 shrink-0 rounded-full ring-1 ring-field" />{o || <Bar />}</span>)}
        </div>
        <Bottom cta={cta} />
      </>
    );
  }
  if (screen === "center") {
    return <><div className="grid flex-1 content-center justify-items-center gap-4"><span className="grid size-16 place-items-center rounded-xl bg-surface-2 text-h2 font-semibold text-strong">{title[0]}</span><p className="text-sm font-semibold text-strong">{title}</p><Bar w="w-32" /></div><Bottom cta={word} target /></>;
  }
  const body = {
    photos: <div className="px-4 pt-2"><span className="block h-24 rounded-lg bg-surface-2" /><Dot className="-mt-8 ml-4 size-16 ring-4 ring-surface" /></div>,
    people: <div className="min-h-0 overflow-hidden"><Rows n={5} /></div>,
    lines: <div className="space-y-3 px-4 pt-2">{[0, 1, 2].map((i) => <span key={i} className="block rounded-lg px-3 py-4 ring-1 ring-line"><Bar w={i ? "w-20" : "w-32"} /></span>)}</div>,
    switches: <div className="space-y-6 px-4 pt-4">{[0, 1, 2].map((i) => <span key={i} className="flex items-center justify-between"><Bar w="w-28" /><span className="flex h-5 w-9 justify-end rounded-full bg-line-strong p-0.5"><span className="size-4 rounded-full bg-surface" /></span></span>)}</div>,
  }[screen];
  return <>{body}<Bottom cta={word} target /></>;
}

/** A plain drawing of Meta's screen for one step: grey shapes, and the one place to tap in colour. The words beside it say the same. */
export function MetaGuideScene({ look: [kind, label, key, scene], p, phone }) {
  const inside = <Screen kind={kind} label={label} mine={key && p[key]} {...scene} />;
  return phone ? (
    <div aria-hidden className="relative mx-auto flex h-[400px] w-[224px] shrink-0 select-none flex-col overflow-hidden rounded-[28px] border-[6px] border-strong bg-surface pt-8 max-md:h-[min(280px,38svh)]">
      <span className="absolute left-1/2 top-2 h-1.5 w-12 -translate-x-1/2 rounded-full bg-strong" />
      <div className="relative flex min-h-0 flex-1 flex-col">{inside}</div>
    </div>
  ) : (
    <div aria-hidden className="mx-auto flex h-[340px] w-full max-w-[340px] select-none flex-col overflow-hidden rounded-xl border-2 border-strong bg-surface max-md:h-[min(280px,38svh)]">
      <div className="flex shrink-0 items-center gap-1.5 bg-strong px-3 py-2.5">{[0, 1, 2].map((i) => <span key={i} className="size-2 rounded-full bg-surface/40" />)}<span className="ml-2 h-3 flex-1 rounded-full bg-surface/20" /></div>
      <div className="relative flex min-h-0 flex-1 flex-col pt-4">{inside}</div>
    </div>
  );
}

/** Beside the two questions: what they are about, in the owner's own name and pictures. */
export function MetaGuidePeek({ insta, p }) {
  const posts = (p.posts || []).slice(0, 3);
  return (
    <div aria-hidden className="mx-auto w-full max-w-[300px] overflow-hidden rounded-xl bg-surface ring-1 ring-line">
      {!insta && (p.cover ? <img src={p.cover} alt="" className="aspect-[2.6] w-full object-cover" /> : <span className="block aspect-[2.6] bg-accent-soft" />)}
      <div className={cx("flex items-center gap-3 px-4", insta ? "py-4" : "pb-4")}>
        {p.face || p.logo ? <img src={p.face || p.logo} alt="" className={cx("size-14 rounded-full bg-surface object-cover ring-4 ring-surface", !insta && "-mt-5")} />
          : <span className={cx("grid size-14 shrink-0 place-items-center rounded-full bg-strong text-title font-semibold text-white ring-4 ring-surface", !insta && "-mt-5")}>{[...(p.name || "A")][0]}</span>}
        <span className={cx("min-w-0", !insta && "pt-3")}>
          <span className="block truncate text-sm font-semibold text-strong">{insta ? p.handle : p.name}</span>
          <span className="flex items-center gap-1 text-xs text-muted">{insta ? <AtSign className="size-3" /> : <Smartphone className="size-3" />} {insta ? "Instagram" : "Facebook Page"}</span>
        </span>
      </div>
      {insta && posts.length > 0 && <div className="grid grid-cols-3 gap-0.5">{posts.map((x) => <img key={x.id} src={x.url} alt="" className="aspect-square w-full object-cover" />)}</div>}
    </div>
  );
}
