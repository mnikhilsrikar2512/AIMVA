import { Link } from "react-router-dom";
import clsx from "clsx";

/** The AIMVA mark and name. Its own file so public pages can show it without loading the app shell. */
export function Logo({ className, to = "/" }) {
  return (
    <Link to={to} className={clsx("flex items-center gap-3", className)} aria-label="AIMVA home">
      <img src="/logo.svg" alt="" className="size-10 drop-shadow-[0_2px_8px_rgba(0,179,192,0.28)]" />
      <span className="font-['Unbounded',var(--font-display)] text-[24px] font-semibold leading-none tracking-[-0.03em] text-strong">aimva</span>
    </Link>
  );
}
