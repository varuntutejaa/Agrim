// Simulator mode: the whole website as it was on SIM_DATE. It is not a separate feature:
// switching it on only changes "today" for the site. Flood risk becomes the MCG risk engine's
// historical storm replay on the satellite rain recorded from 08:30 that day (GET /engine/at),
// not a forecast; the weather panels show that day's IMD gauge rain (GET /rain/imd) with
// temperature and sky from the Open-Meteo archive, trip checks and Agrim Sathi use that day, and
// the community feed shows only reports from on or before it. Every page says the simulator is on.
// On by default; each visitor's choice is remembered in this browser.
import { useSyncExternalStore } from "react";

export const SIM_DATE = "2026-08-23";
export const SIM_LABEL = { en: "23 Aug 2026", hi: "23 अगस्त 2026" } as const;

const KEY = "agrim.simulator";
const subs = new Set<() => void>();
let on = load();

function load(): boolean {
  try {
    const v = localStorage.getItem(KEY);
    return v === null ? true : v === "on";
  } catch {
    return true;
  }
}

export function setSim(value: boolean) {
  on = value;
  try { localStorage.setItem(KEY, value ? "on" : "off"); } catch { /* private mode: this visit only */ }
  subs.forEach((f) => f());
}

const subscribe = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };

/** True while the simulator is on (re-renders when it changes). */
export const useSim = () => useSyncExternalStore(subscribe, () => on);
export const simOn = () => on;
/** The simulator's date, or null when the site shows today. */
export const simDate = () => (on ? SIM_DATE : null);

/** "Now" in simulator mode: today's clock time (IST) on the simulator's date. */
export function simNow(): Date {
  const t = new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour12: false });
  return new Date(`${SIM_DATE}T${t}+05:30`);
}
