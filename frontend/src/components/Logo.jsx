import { Link } from "react-router-dom";
import clsx from "clsx";

/** The AIMVA mark and name. Its own file so public pages can show it without loading the app shell. */
export function Logo({ className, to = "/", dark = false }) {
  return (
    <Link to={to} className={clsx("flex items-center gap-3", className)} aria-label="AIMVA home">
      <img src="/logo.svg" alt="" className="size-10 drop-shadow-[0_2px_8px_rgba(0,179,192,0.28)]" />
      <img src={dark ? "/wordmark-dark.svg" : "/wordmark.svg"} alt="" className="h-[24px] w-auto" />
    </Link>
  );
}
