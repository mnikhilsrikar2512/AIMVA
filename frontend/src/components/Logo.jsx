import { Link } from "react-router-dom";
import clsx from "clsx";

/** The AIMVA mark and name. Its own file so public pages can show it without loading the app shell. */
export function Logo({ className, to = "/" }) {
  return (
    <Link to={to} className={clsx("flex items-center gap-2.5", className)} aria-label="AIMVA home">
      <img src="/logo.svg" alt="" className="size-8 drop-shadow-[0_2px_6px_rgba(0,179,192,0.25)]" />
      <span className="font-display text-[19px] font-semibold tracking-[-0.01em] text-strong">AIMVA</span>
    </Link>
  );
}
