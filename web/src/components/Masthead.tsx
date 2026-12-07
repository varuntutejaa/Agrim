// The header on every page: one row with the Agrim logo, the main pages, place search, the
// Live / Storm replay switch, the language and MCG sign-in.
// On phones and small tablets the pages, search and switches move into a menu.
// Public pages (Home, Map, Community, About) are open to everyone. MCG staff sign in from the
// button on the right; their pages appear only for the roles that may use them (api/auth.py).
import { useEffect, useRef, useState } from "react";
import { ROLE_LABEL, type StaffUser, can } from "../auth";
import type { AboutTab, View } from "../types";
import { type Lang, t } from "../i18n";
import { type Place, setPlace } from "../live/store";
import Logo from "./Logo";
import PlaceSearch from "./PlaceSearch";
import NavMenu, { type MenuItem } from "./NavMenu";

// "forecast" is the Map page; the storm replay is a switch for the whole site, not a page.
const PUBLIC_KEYS = ["home", "forecast", "community", "about"] as const;
/** The staff pages a signed-in user's role may open. */
export function staffViews(u: StaffUser | null): ("ops" | "field" | "field-collection")[] {
  const v: ("ops" | "field" | "field-collection")[] = [];
  if (can(u, "dashboard:view")) v.push("ops");
  if (can(u, u?.demo ? "collection:demo" : "collection:inspect")) v.push("field-collection");
  if (can(u, "field:submit") || (!u?.demo && can(u, "dashboard:view"))) v.push("field");
  return v;
}

type Props = {
  view: View;
  onView: (v: View) => void;
  updated?: string;
  lang: Lang;
  onLang: (l: Lang) => void;
  unavailable?: boolean;   // live risk can't be shown (no forecast, too old, or the server can't be reached)
  aboutTab?: AboutTab;
  onAbout?: (tab: AboutTab) => void;
  staff?: StaffUser | null;
  onSignIn?: () => void;
  onSignOut?: () => void;
  onSearch?: () => void;   // a place was picked in the search
  sim?: boolean;           // storm replay: the site shows a past day (sim.ts)
  onSim?: (on: boolean) => void;
};

const ABOUT_ITEMS: Record<Lang, [AboutTab, string][]> = {
  en: [
    ["about", "About Agrim"],
    ["method", "How risk is estimated"],
    ["data", "Data & assumptions"],
    ["sensors", "Sensors"],
    ["sources", "Sources & credits"],
  ],
  hi: [
    ["about", "Agrim के बारे में"],
    ["method", "जोखिम का अनुमान कैसे लगता है"],
    ["data", "डेटा और मान्यताएँ"],
    ["sensors", "सेंसर"],
    ["sources", "स्रोत और आभार"],
  ],
};

const linkClass = (current: boolean) =>
  `inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-inner px-2.5 text-[14.5px] font-semibold xl:px-3 transition-colors ${
    current ? "bg-accent-soft text-accent" : "text-ink-2 hover:bg-paper-2 hover:text-ink"}`;

/** Live or the historical storm replay, as two segments. */
function ModeSwitch({ sim, onSim, unavailable, updated, lang, full = false }: {
  sim: boolean; onSim?: (on: boolean) => void; unavailable: boolean; updated?: string; lang: Lang; full?: boolean;
}) {
  const s = t(lang);
  const seg = (on: boolean) => `inline-flex h-8 items-center justify-center gap-1.5 whitespace-nowrap rounded-[7px] px-2.5 text-[13px] font-semibold transition-colors ${full ? "flex-1" : ""} ${
    on ? "bg-paper text-ink shadow-[0_1px_2px_rgb(21_35_44/0.12)]" : "text-muted hover:text-ink"}`;
  return (
    <div role="group" aria-label={s.mode} className={`inline-flex items-center gap-0.5 rounded-inner bg-paper-3 p-0.5 ${full ? "w-full" : ""}`}>
      <button type="button" className={seg(!sim)} aria-pressed={!sim} onClick={() => onSim?.(false)}
        title={unavailable ? s.unavailableTip : s.liveTip(updated)}>
        <span className={`inline-block h-2 w-2 rounded-full ${unavailable ? "bg-accent-2" : `bg-dot-green ${sim ? "" : "live-dot"}`}`} aria-hidden />
        {s.live}
        {unavailable && <span className="sr-only">: {s.unavailableTip}</span>}
      </button>
      <button type="button" className={seg(sim)} aria-pressed={sim} onClick={() => onSim?.(true)}
        title={sim ? s.staff.simOnNote : s.staff.simOffNote}>
        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" />
        </svg>
        {s.replay}
      </button>
    </div>
  );
}

function LangToggle({ lang, onLang, className = "" }: { lang: Lang; onLang: (l: Lang) => void; className?: string }) {
  const s = t(lang);
  const other: Lang = lang === "en" ? "hi" : "en";
  return (
    <button type="button" onClick={() => onLang(other)} lang={other} aria-label={`${s.language}: ${s.otherLang}`}
      className={`h-9 items-center gap-1.5 rounded-inner px-2.5 text-[13.5px] font-semibold text-ink-2 hover:bg-paper-2 hover:text-ink ${className}`}>
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3Z" />
      </svg>
      {s.otherLang}
    </button>
  );
}

const SearchIcon = ({ className = "h-4 w-4" }: { className?: string }) => (
  <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
    <circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" />
  </svg>
);

export default function Masthead({ view, onView, updated, lang, onLang, unavailable = false,
  aboutTab, onAbout, staff = null, onSignIn, onSignOut, onSearch, sim = false, onSim }: Props) {
  const s = t(lang);
  const staffKeys = staffViews(staff);
  const [menu, setMenu] = useState(false);          // the phone / tablet menu
  const [finder, setFinder] = useState(false);      // the search popover on mid-size screens
  const finderBox = useRef<HTMLDivElement>(null);
  const searchTrigger = useRef<HTMLButtonElement>(null);
  const menuTrigger = useRef<HTMLButtonElement>(null);
  const showMode = view !== "field-collection" && (sim || view === "forecast" || view === "ops" || view === "field");
  useEffect(() => { setMenu(false); setFinder(false); }, [view, aboutTab]);
  useEffect(() => {
    if (!menu) return;
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setMenu(false); menuTrigger.current?.focus(); }
    };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [menu]);
  useEffect(() => {
    if (!finder) return;
    const away = (e: MouseEvent) => { if (!finderBox.current?.contains(e.target as Node)) setFinder(false); };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) { setFinder(false); searchTrigger.current?.focus(); }
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [finder]);

  const aboutItems: MenuItem[] = ABOUT_ITEMS[lang].map(([k, label]) => ({
    key: k, label, checked: view === "about" && aboutTab === k, onSelect: () => onAbout?.(k),
  }));
  const picked = (place: Place | null) => { setPlace(place); setMenu(false); setFinder(false); onSearch?.(); };

  const staffItems: MenuItem[] = [
    ...staffKeys.map((k) => ({ key: k, label: s.tabs[k], onSelect: () => onView(k) })),
    { key: "signout", label: s.staff.signOut, onSelect: () => onSignOut?.() },
  ];

  return (
    <header className="site-masthead relative z-40 shrink-0 border-b border-rule bg-paper">
      <a href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}
        className="sr-only z-50 rounded-inner bg-accent px-3 py-2 font-semibold text-accent-ink focus:not-sr-only focus:absolute focus:left-3 focus:top-2">
        {s.skip}
      </a>
      <div className="mx-auto flex h-[68px] max-w-[1440px] items-center gap-3 px-4 lg:gap-4 lg:px-5 xl:gap-6 xl:px-7">
        <button type="button" onClick={() => { setMenu(false); setFinder(false); onView("home"); }} aria-label={s.homeLabel} className="shrink-0 rounded-inner text-left">
          <Logo tagline={s.subtitle} />
        </button>

        {/* Main pages (computers). */}
        <nav aria-label="Main" className="hidden shrink-0 items-center gap-0.5 lg:flex xl:gap-1">
          {PUBLIC_KEYS.map((key) => key === "about" ? (
            <NavMenu key={key} label={s.tabs.about} items={aboutItems} trigger={s.tabs.about}
              triggerClass={linkClass(view === "about")} />
          ) : (
            <button key={key} type="button" onClick={() => onView(key)} aria-current={view === key ? "page" : undefined}
              className={linkClass(view === key)}>
              {s.tabs[key]}
            </button>
          ))}
          {staffKeys.includes("ops") && (
            <>
              <span className="mx-1.5 h-5 w-px bg-rule" aria-hidden />
              <button type="button" onClick={() => onView("ops")} aria-current={view === "ops" ? "page" : undefined} className={linkClass(view === "ops")}>
                {s.tabs.ops}
              </button>
            </>
          )}
          {staffKeys.includes("field-collection") && (
            <button type="button" onClick={() => onView("field-collection")} aria-current={view === "field-collection" ? "page" : undefined}
              className={linkClass(view === "field-collection")}>
              {s.tabs["field-collection"]}
            </button>
          )}
        </nav>

        <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-1.5 xl:gap-2">
          {/* Search: a box on wide screens, a button with a popover on mid-size ones. */}
          <div className="hidden min-w-[200px] max-w-[440px] flex-1 xl:block">
            <PlaceSearch lang={lang} onPicked={picked} onMap={() => picked(null)} placeholder={s.searchShort} />
          </div>
          <div ref={finderBox} className="xl:hidden">
            <button ref={searchTrigger} type="button" onClick={() => { setMenu(false); setFinder((f) => !f); }} aria-expanded={finder} aria-label={s.search}
              className="inline-flex h-10 w-10 items-center justify-center gap-2 rounded-inner border border-rule bg-paper-2 text-muted hover:text-ink ">
              <SearchIcon />
            </button>
            {finder && (
              <div className="absolute right-4 top-full z-[80] mt-2 w-[min(380px,calc(100vw-32px))] rounded-card border border-rule bg-paper p-2 shadow-[var(--shadow-pop)]">
                <PlaceSearch lang={lang} onPicked={picked} onMap={() => picked(null)} autoFocus />
              </div>
            )}
          </div>

          {showMode && <div className="hidden shrink-0 md:block">
            <ModeSwitch sim={sim} onSim={onSim} unavailable={unavailable} updated={updated} lang={lang} />
          </div>}
          <LangToggle lang={lang} onLang={onLang} className="hidden shrink-0 md:inline-flex" />

          {/* MCG staff: sign in, or the signed-in account. */}
          <div className="hidden shrink-0 lg:block">
            {staff ? (
              <NavMenu label={`${s.staff.signedInAs} ${staff.username}`} align="right" items={staffItems}
                triggerClass="inline-flex h-9 items-center gap-2 rounded-full border border-rule bg-paper py-0.5 pl-0.5 pr-2.5 text-[13px] font-semibold text-ink hover:bg-paper-2"
                trigger={<>
                  <span className="grid h-8 w-8 place-items-center rounded-full bg-accent text-[11.5px] font-bold uppercase text-accent-ink" aria-hidden>
                    {staff.username.slice(0, 2)}
                  </span>
                  <span className="hidden max-w-[120px] truncate 2xl:inline">{staff.username}</span>
                </>}
                footer={<p className="mt-1 border-t border-rule px-3 pb-1 pt-2 text-[12px] text-muted">
                  {s.staff.signedInAs} <b className="text-ink">{staff.username}</b> · {ROLE_LABEL[staff.role]}{staff.zone ? ` · Zone ${staff.zone}` : ""}
                </p>} />
            ) : onSignIn && (
              <button type="button" onClick={onSignIn} aria-current={view === "login" ? "page" : undefined}
                className="btn btn--primary min-h-10 whitespace-nowrap rounded-full px-3.5 text-[13.5px] xl:px-4">
                {s.staff.login}
              </button>
            )}
          </div>

          {/* Phones and tablets: the menu. */}
          <button ref={menuTrigger} type="button" className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-inner border border-rule text-ink lg:hidden"
            aria-expanded={menu} aria-controls="site-menu" aria-label={menu ? s.closeMenu : s.menu}
            onClick={() => { setFinder(false); setMenu((m) => !m); }}>
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
              {menu ? <path d="M6 6l12 12M18 6 6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
            </svg>
          </button>
        </div>
      </div>

      {menu && (
        <div id="site-menu" className="absolute inset-x-0 top-full z-[90] max-h-[calc(100dvh-100px)] overflow-y-auto border-b border-rule bg-paper px-4 pb-5 pt-3 shadow-[var(--shadow-pop)] lg:hidden">
          <nav aria-label="Main" className="grid gap-0.5">
            {[...PUBLIC_KEYS, ...staffKeys].map((key) => (
              <button key={key} type="button" onClick={() => { setMenu(false); onView(key); }} aria-current={view === key ? "page" : undefined}
                className={`flex h-11 items-center rounded-inner px-3 text-left text-[15px] font-semibold ${view === key ? "bg-accent-soft text-accent" : "text-ink hover:bg-paper-2"}`}>
                {s.tabs[key]}
              </button>
            ))}
          </nav>
          <div className="mt-3 grid gap-3 border-t border-rule pt-3">
            {showMode && <div className="md:hidden">
              <ModeSwitch sim={sim} onSim={onSim} unavailable={unavailable} updated={updated} lang={lang} full />
            </div>}
            {updated && <p className="text-[12.5px] text-muted">{s.updated}: {updated}</p>}
            <div className="flex items-center justify-between gap-2">
              <LangToggle lang={lang} onLang={onLang} className="inline-flex md:hidden" />
              {staff ? (
                <span className="flex items-center gap-2 text-[13px]">
                  <span className="text-muted">{staff.username} · {ROLE_LABEL[staff.role]}</span>
                  <button type="button" className="btn btn--sm" onClick={onSignOut}>{s.staff.signOut}</button>
                </span>
              ) : onSignIn && (
                <button type="button" className="btn btn--sm btn--primary ml-auto" onClick={() => { setMenu(false); onSignIn(); }}>{s.staff.login}</button>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
