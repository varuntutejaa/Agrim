// The top of every page, in the style of Indian government portals (GIGW):
//   a tricolour band; a utility bar (skip link, pilot notice, text size, language);
//   the header with the flag and the name; a navy navigation band with icons, a
//   sliding saffron marker under the current page, dropdowns for the Map's modes
//   and the About pages, and the forecast's status on the right.
// Public pages (Home, Map, About) are open to everyone. MCG staff sign in from the
// button at the top right; their pages (desk, field check) appear only for the roles
// that may use them (api/auth.py).
// It says plainly on every page that Agrim is a pilot, not an official MCG or
// Government of India website.
import { Fragment, useEffect, useLayoutEffect, useRef, useState } from "react";
import { ROLE_LABEL, type StaffUser, can } from "../auth";
import type { AboutTab, View } from "../types";
import { type Lang, t } from "../i18n";
import IndiaFlag from "./IndiaFlag";
import PlaceSearch from "./PlaceSearch";
import NavMenu, { type MenuItem } from "./NavMenu";
import { useActiveInView } from "./ui";

// "forecast" is the Map page; drainage and the simulator are modes of it, not pages of their own.
const PUBLIC_KEYS: View[] = ["home", "forecast", "community", "about"];
/** The staff pages a signed-in user's role may open. */
export function staffViews(u: StaffUser | null): View[] {
  const v: View[] = [];
  if (can(u, "dashboard:view")) v.push("ops");
  if (can(u, "field:submit") || can(u, "dashboard:view")) v.push("field");
  return v;
}

export type MapMode = "live" | "drainage" | "sim" | "xfactor";
export type MapState = { sim: boolean; drainage: boolean; xFactor: boolean };

type Props = {
  view: View;
  onView: (v: View) => void;
  updated?: string;
  lang: Lang;
  onLang: (l: Lang) => void;
  stale?: boolean;         // forecast older than 12 h
  stored?: boolean;        // showing the stored copy while the live server wakes
  mapState?: MapState;     // which Map modes are on (ticks in the Map menu)
  onMapMode?: (m: MapMode) => void;
  aboutTab?: AboutTab;
  onAbout?: (tab: AboutTab) => void;
  staff?: StaffUser | null;
  onSignIn?: () => void;
  onSignOut?: () => void;
  onSearch?: () => void;   // a place was picked in the top search
  sim?: boolean;           // simulator mode: the site shows a past day (sim.ts)
  onSim?: (on: boolean) => void;
};

// A− A A+: scales the reading panels (see .text-scale in index.css), remembered in this browser.
const ZOOMS = [0.9, 1, 1.15] as const;
const ZOOM_KEY = "agrim.textZoom";
function useTextZoom(): [number, (z: number) => void] {
  const [zoom, setZoom] = useState<number>(() => {
    try { const v = Number(localStorage.getItem(ZOOM_KEY)); return (ZOOMS as readonly number[]).includes(v) ? v : 1; } catch { return 1; }
  });
  useEffect(() => {
    document.documentElement.style.setProperty("--text-zoom", String(zoom));
    try { localStorage.setItem(ZOOM_KEY, String(zoom)); } catch { /* private mode */ }
  }, [zoom]);
  return [zoom, setZoom];
}

const ICON: Record<string, React.ReactNode> = {
  home: <path d="M3.5 10.5 12 4l8.5 6.5V20a1 1 0 0 1-1 1H15v-6H9v6H4.5a1 1 0 0 1-1-1v-9.5Z" />,
  forecast: <path d="M9 3 3 6v15l6-3 6 3 6-3V3l-6 3-6-3Zm0 0v15m6-12v15" />,
  ops: <><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4V3h6v1M8.5 10h7M8.5 14h7M8.5 18h4" /></>,
  about: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7.5v.01" /></>,
  field: <><path d="M4 8h3l2-3h6l2 3h3v11H4V8Z" /><circle cx="12" cy="13" r="3.5" /></>,
  community: <><circle cx="9" cy="8" r="3" /><circle cx="17" cy="9.5" r="2.4" /><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5M14.5 15.2c.8-.5 1.6-.7 2.5-.7 2.2 0 3.8 1.5 4.3 4.5" /></>,
  simulator: <><path d="M7 15a4 4 0 0 1-.6-7.96A5.5 5.5 0 0 1 17 8a3.5 3.5 0 0 1 .5 6.97" /><path d="M9 17l-1 3M13 17l-1 3M17 17l-1 3" /></>,
};

const ABOUT_ITEMS: [AboutTab, string, string][] = [
  ["about", "About Agrim", "What it does, who it is for, and how it works"],
  ["backtest", "Backtest", "The rules re-run on past monsoon days"],
  ["overrides", "Public overrides", "Every change an officer made, with the reason"],
  ["data", "Data & assumptions", "What runs on public data, and what MCG would add"],
  ["sensors", "Sensors & infrastructure", "Proposed gauges and their costs"],
  ["sources", "Sources & credits", "Every dataset, licence and tool"],
];

/** The saffron marker under the current page, sliding between items. */
function useMarker(dep: unknown) {
  const row = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ left: number; width: number } | null>(null);
  useLayoutEffect(() => {
    const measure = () => {
      const el = row.current?.querySelector<HTMLElement>('[data-current="true"]');
      setBox(el ? { left: el.offsetLeft, width: el.offsetWidth } : null);
    };
    measure();
    window.addEventListener("resize", measure);
    document.fonts?.ready.then(measure).catch(() => {});
    return () => window.removeEventListener("resize", measure);
  }, [dep]);
  return [row, box] as const;
}

export default function Masthead({ view, onView, updated, lang, onLang, stale = false, stored = false,
  mapState, onMapMode, aboutTab, onAbout, staff = null, onSignIn, onSignOut, onSearch, sim = false, onSim }: Props) {
  const s = t(lang);
  const nav = useActiveInView<HTMLElement>(view);
  const [zoom, setZoom] = useTextZoom();
  const staffKeys = staffViews(staff);
  const [row, marker] = useMarker(`${view}-${lang}-${staffKeys.join()}`);

  const mapItems: MenuItem[] | null = onMapMode ? [
    { key: "live", label: s.nav.live, note: s.nav.liveNote, checked: view === "forecast" && !!mapState && !mapState.sim,
      onSelect: () => onMapMode("live") },
    { key: "drainage", label: s.nav.drainage, note: s.nav.drainageNote,
      checked: view === "forecast" && !!mapState?.drainage && !mapState.sim, onSelect: () => onMapMode("drainage") },
    { key: "sim", label: s.nav.sim, note: s.nav.simNote, checked: view === "forecast" && !!mapState?.sim,
      onSelect: () => onMapMode("sim") },
    { key: "xfactor", label: s.nav.xfactor, note: s.nav.xfactorNote, checked: view === "forecast" && !!mapState?.xFactor,
      onSelect: () => onMapMode("xfactor") },
  ] : null;
  const aboutItems: MenuItem[] | null = onAbout ? ABOUT_ITEMS.map(([k, label, note]) => ({
    key: k, label, note, checked: view === "about" && aboutTab === k, onSelect: () => onAbout(k),
  })) : null;

  const statusTone = sim || stored || stale ? "warn" : "live";
  const statusWord = sim ? s.staff.simPill : stored ? s.storedLabel : stale ? s.nav.old : s.nav.liveShort;
  return (
    <header className="bg-paper text-ink">
      {/* Tricolour band */}
      <div aria-hidden className="border-b border-rule">
        <div className="h-1 bg-accent-2" /><div className="h-1 bg-paper" /><div className="h-1 bg-india-green" />
      </div>

      {/* Utility bar */}
      <div className="border-b border-rule bg-paper-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-1 text-[12px] md:px-6">
          <a href="#main" className="link sr-only font-semibold focus:not-sr-only">{s.skip}</a>
          <span className="text-ink-2"><span className="sm:hidden">{s.pilotShort}</span><span className="hidden sm:inline">{s.pilot}</span></span>
          <div className="ml-auto flex items-center gap-3">
            <div role="group" aria-label={s.textSize} className="flex items-center gap-1">
              {ZOOMS.map((z, i) => (
                <button key={z} type="button" onClick={() => setZoom(z)} aria-pressed={zoom === z}
                  aria-label={[s.textSmaller, s.textNormal, s.textLarger][i]}
                  className={`min-h-7 min-w-7 rounded-inner border px-1.5 font-semibold transition-colors ${zoom === z ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper text-accent hover:bg-accent-soft"}`}>
                  {["A−", "A", "A+"][i]}
                </button>
              ))}
            </div>
            <div role="group" aria-label="Language" className="flex items-center gap-1">
              {(["en", "hi"] as Lang[]).map((l) => (
                <button key={l} type="button" onClick={() => onLang(l)} aria-pressed={lang === l} lang={l}
                  className={`min-h-7 rounded-inner border px-2 font-semibold transition-colors ${lang === l ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper text-accent hover:bg-accent-soft"}`}>
                  {l === "en" ? "English" : "हिन्दी"}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Header: flag and name */}
      <div className="flex items-center gap-4 px-4 py-2.5 md:px-6">
        <button type="button" onClick={() => onView("home")} aria-label={s.homeLabel} className="group flex min-w-0 items-center gap-3 text-left">
          <IndiaFlag title={s.flag} className="h-8 w-12 shrink-0 border border-rule transition-transform group-hover:scale-105 md:h-9 md:w-[54px]" />
          <span className="min-w-0">
            <span className="block text-[24px] font-bold leading-none text-accent md:text-[26px]">Agrim</span>
            <span className="mt-1 block truncate text-[13px] font-medium text-ink-2">{s.subtitle}</span>
          </span>
        </button>
        {/* Search a place: opens the Map with its live details. */}
        <div className="ml-auto hidden min-w-0 flex-1 justify-center px-4 md:flex">
          <PlaceSearch lang={lang} onPicked={() => onSearch?.()} />
        </div>
        {/* MCG staff: sign in, or who is signed in. */}
        <div className="flex shrink-0 items-center gap-2 md:ml-0 ml-auto">
          {staff ? (
            <>
              <span className="hidden items-center gap-2 rounded-full border border-rule bg-paper-2 py-1 pl-1 pr-3 text-[13px] sm:inline-flex">
                <span className="grid h-7 w-7 place-items-center rounded-full bg-accent text-[12px] font-bold uppercase text-accent-ink" aria-hidden>
                  {staff.username.slice(0, 2)}
                </span>
                <span className="leading-tight">
                  <span className="block font-semibold">{staff.username}</span>
                  <span className="block text-[11.5px] text-ink-2">{ROLE_LABEL[staff.role]}{staff.zone ? ` · Zone ${staff.zone}` : ""}</span>
                </span>
              </span>
              <button type="button" className="btn btn--sm" onClick={onSignOut}>{s.staff.signOut}</button>
            </>
          ) : onSignIn && (
            <button type="button" className={`btn btn--sm ${view === "login" ? "btn--primary" : "border-accent text-accent"}`} onClick={onSignIn}
              aria-current={view === "login" ? "page" : undefined}>
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <rect x="5" y="10.5" width="14" height="10" rx="2" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
              </svg>
              {s.staff.login}
            </button>
          )}
        </div>
        {/* On phones the status sits here; on wider screens it is in the navigation band. */}
        {updated && (
          <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-1 text-[12px] md:hidden ${statusTone === "warn" ? "border-accent-2 bg-saffron-soft font-semibold text-saffron-ink" : "border-rule text-ink-2"}`}>
            <span className={`inline-block h-1.5 w-1.5 rounded-full ${statusTone === "warn" ? "bg-accent-2" : "bg-dot-green"}`} aria-hidden />
            {statusWord} · {sim ? updated : updated.split(",")[0]}
          </span>
        )}
      </div>

      {/* Navigation band */}
      <nav ref={nav} aria-label="Main" className="navband overflow-x-auto md:overflow-visible">
        <div className="flex items-stretch px-2 md:px-4">
          <div ref={row} className="relative flex items-stretch">
            {[...PUBLIC_KEYS, ...staffKeys].map((key) => {
              const current = view === key;
              const menu = key === "forecast" ? mapItems : key === "about" ? aboutItems : null;
              return (
                <Fragment key={key}>
                {key === staffKeys[0] && (
                  <span className="mx-2 my-2.5 flex items-center border-l border-white/30 pl-2 text-[11px] font-semibold uppercase tracking-wide text-white/70">
                    {s.staff.area}
                  </span>
                )}
                <div data-current={current} className={`nav-item ${current ? "is-current" : ""}`}>
                  <button type="button" onClick={() => onView(key)} aria-current={current ? "page" : undefined} className="nav-link">
                    <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8"
                      strokeLinecap="round" strokeLinejoin="round" aria-hidden>{ICON[key]}</svg>
                    <span>{s.tabs[key]}</span>
                  </button>
                  {menu && <NavMenu label={key === "forecast" ? s.nav.mapMenu : s.nav.aboutMenu} items={menu} />}
                </div>
                {key === "about" && (
                  <>
              {/* The simulator: a switch, not a page. On, the whole site shows a past day (sim.ts). */}
              <div className={`nav-item ${sim ? "bg-accent-2/90" : ""}`} title={sim ? s.staff.simOnNote : s.staff.simOffNote}>
                <button type="button" className="nav-link" aria-pressed={sim} onClick={() => onSim?.(!sim)}
                  aria-label={`${s.tabs.simulator}: ${sim ? s.staff.simOnNote : s.staff.simOffNote}`}>
                  <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8"
                    strokeLinecap="round" strokeLinejoin="round" aria-hidden>{ICON.simulator}</svg>
                  <span>{s.tabs.simulator}</span>
                  {/* the switch */}
                  <span className={`relative inline-flex h-5 w-9 items-center rounded-full border transition-colors ${sim ? "border-white bg-white" : "border-white/50 bg-white/10"}`} aria-hidden>
                    <span className={`absolute h-3.5 w-3.5 rounded-full transition-all ${sim ? "left-[18px] bg-accent-2" : "left-[2px] bg-white/80"}`} />
                  </span>
                  <span className="text-[11px] font-bold uppercase tracking-wide">{sim ? s.staff.simOn : s.staff.simOff}</span>
                </button>
              </div>
                  </>
                )}
                </Fragment>
              );
            })}
            {marker && <span className="nav-marker" style={{ transform: `translateX(${marker.left}px)`, width: marker.width }} aria-hidden />}
          </div>
          {updated && (
            <span className={`nav-status hidden md:inline-flex ${statusTone === "warn" ? "is-warn" : ""}`} role="status">
              <span className={`inline-block h-2 w-2 rounded-full ${statusTone === "warn" ? "bg-accent-2" : "live-dot bg-dot-green"}`} aria-hidden />
              <span className="font-semibold">{statusWord}</span>
              <span className="opacity-80">· {updated}</span>
            </span>
          )}
        </div>
      </nav>
    </header>
  );
}
