// lucide-react 1.x dropped brand logos, so the ones we use are drawn here
// with the same shapes and the same props (size, strokeWidth, className).
import { createLucideIcon } from "lucide-react";

export const Facebook = createLucideIcon("facebook", [
  ["path", { d: "M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z", key: "1jg4f8" }],
]);

export const Linkedin = createLucideIcon("linkedin", [
  ["path", { d: "M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z", key: "c2jq9f" }],
  ["rect", { width: "4", height: "12", x: "2", y: "9", key: "mk3on5" }],
  ["circle", { cx: "4", cy: "4", r: "2", key: "bt5ra8" }],
]);

export const Instagram = createLucideIcon("instagram", [
  ["rect", { width: "20", height: "20", x: "2", y: "2", rx: "5", key: "ig1" }],
  ["circle", { cx: "12", cy: "12", r: "4", key: "ig2" }],
  ["path", { d: "M17.5 6.5h.01", key: "ig3" }],
]);

export const Youtube = createLucideIcon("youtube", [
  ["rect", { width: "20", height: "14", x: "2", y: "5", rx: "4", key: "yt1" }],
  ["path", { d: "m10 9 5 3-5 3z", key: "yt2" }],
]);

export const XLogo = createLucideIcon("x-logo", [
  ["path", { d: "M4 4l16 16M20 4 4 20", key: "x1" }],
]);
