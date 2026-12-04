// The top of every page, in the style of Indian government portals (GIGW):
//   a tricolour band; a utility bar (skip link, pilot notice, text size, language);
//   the header with the flag and the name; a navy navigation band.
// It says plainly on every page that Agrim is a pilot, not an official MCG or
// Government of India website.
import { useEffect, useState } from "react";
import type { View } from "../types";
import { type Lang, t } from "../i18n";
import IndiaFlag from "./IndiaFlag";
import { useActiveInView } from "./ui";

// "forecast" is the Map page; drainage and the simulator are modes of it, not pages of their own.
const VIEW_KEYS: View[] = ["home", "forecast", "ops", "about"];

type Props = {
  view: View;
  onView: (v: View) => void;
  updated?: string;
  lang: Lang;
  onLang: (l: Lang) => void;
  stale?: boolean;         // forecast older than 12 h
  stored?: boolean;        // showing the stored copy while the live server wakes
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

export default function Masthead({ view, onView, updated, lang, onLang, stale = false, stored = false }: Props) {
  const s = t(lang);
  const nav = useActiveInView<HTMLElement>(view);
  const [zoom, setZoom] = useTextZoom();
  return (
    <header className="bg-paper text-ink">
      {/* Tricolour band */}
      <div aria-hidden className="border-b border-rule">
        <div className="h-1 bg-accent-2" /><div className="h-1 bg-paper" /><div className="h-1 bg-india-green" />
      </div>

      {/* Utility bar */}
      <div className="border-b border-rule bg-paper-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-1.5 text-[12px] md:px-6">
          <a href="#main" className="link sr-only font-semibold focus:not-sr-only">{s.skip}</a>
          <span className="text-ink-2"><span className="sm:hidden">{s.pilotShort}</span><span className="hidden sm:inline">{s.pilot}</span></span>
          <div className="ml-auto flex items-center gap-3">
            <div role="group" aria-label={s.textSize} className="flex items-center gap-1">
              {ZOOMS.map((z, i) => (
                <button key={z} type="button" onClick={() => setZoom(z)} aria-pressed={zoom === z}
                  aria-label={[s.textSmaller, s.textNormal, s.textLarger][i]}
                  className={`min-h-7 min-w-7 rounded-inner border px-1.5 font-semibold ${zoom === z ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper text-accent hover:bg-accent-soft"}`}>
                  {["A−", "A", "A+"][i]}
                </button>
              ))}
            </div>
            <div role="group" aria-label="Language" className="flex items-center gap-1">
              {(["en", "hi"] as Lang[]).map((l) => (
                <button key={l} type="button" onClick={() => onLang(l)} aria-pressed={lang === l} lang={l}
                  className={`min-h-7 rounded-inner border px-2 font-semibold ${lang === l ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper text-accent hover:bg-accent-soft"}`}>
                  {l === "en" ? "English" : "हिन्दी"}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Header: flag and name */}
      <div className="flex items-center gap-4 px-4 py-3 md:px-6">
        <button type="button" onClick={() => onView("home")} aria-label={s.homeLabel} className="flex min-w-0 items-center gap-3 text-left">
          <IndiaFlag title={s.flag} className="h-8 w-12 shrink-0 border border-rule md:h-10 md:w-[60px]" />
          <span className="min-w-0">
            <span className="block text-[24px] font-bold leading-none text-accent md:text-[28px]">Agrim</span>
            <span className="mt-1 block truncate text-[13px] font-medium text-ink-2 md:text-[14px]">{s.subtitle}</span>
          </span>
        </button>
        {updated && (
          <span className={`ml-auto hidden rounded-inner border px-2.5 py-1 text-[12px] sm:inline ${stale || stored ? "border-accent-2 bg-saffron-soft font-semibold text-saffron-ink" : "border-rule text-ink-2"}`}>
            {stored ? s.storedLabel : s.updated} {updated}{stale ? `, ${lang === "hi" ? "पुराना" : "old"}` : ""}
          </span>
        )}
      </div>

      {/* Navigation band */}
      <nav ref={nav} aria-label="Main" className="navband overflow-x-auto">
        <div className="cells px-2 md:px-4">
          {VIEW_KEYS.map((key) => (
            <button key={key} type="button" onClick={() => onView(key)} aria-current={view === key ? "page" : undefined} className="cell">
              {s.tabs[key]}
            </button>
          ))}
        </div>
      </nav>
    </header>
  );
}
