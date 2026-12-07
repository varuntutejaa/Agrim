// Search a place in Gurugram. Picking one opens the Map with that place's live weather, the
// engine's risk near it and the nearest waterlogging points. Sources: live/places.ts.
import { useEffect, useId, useRef, useState } from "react";
import type { Lang } from "../i18n";
import { gazetteerHits } from "../live/gazetteer";
import { coordinatePlace, merge, searchPlaces } from "../live/places";
import type { Place } from "../live/store";

const T = {
  en: { label: "Search a place in Gurugram", ph: "Search a place, society or sector", approx: "approximate",
    none: "No matching place. Try a nearby sector or paste coordinates.",
    offline: "No local match. Online search is temporarily unavailable.", retry: "Retry search",
    map: "Choose on map", pin: "Map pin", loading: "Searching…",
    mcg: "Waterlogging point", credit: "© OpenStreetMap contributors" },
  hi: { label: "गुरुग्राम में जगह खोजें", ph: "जगह, सोसाइटी या सेक्टर खोजें", approx: "अनुमानित",
    none: "जगह नहीं मिली। पास का सेक्टर खोजें या स्थान के निर्देशांक पेस्ट करें।",
    offline: "स्थानीय जगह नहीं मिली। ऑनलाइन खोज अभी उपलब्ध नहीं है।", retry: "फिर खोजें",
    map: "नक्शे पर चुनें", pin: "नक्शे की जगह", loading: "खोज रहे हैं…",
    mcg: "जलभराव पॉइंट", credit: "© OpenStreetMap contributors" },
};

export default function PlaceSearch({
  lang, onPicked, onMap, label, placeholder, size = "md", autoFocus = false, approximate = true, inline = false,
}: {
  lang: Lang; onPicked: (place: Place) => void; onMap?: () => void; label?: string; placeholder?: string;
  size?: "md" | "lg"; autoFocus?: boolean; approximate?: boolean; inline?: boolean;
}) {
  const big = size === "lg";
  const s = T[lang];
  const [q, setQ] = useState("");
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [activeKey, setActiveKey] = useState<string>();
  const [state, setState] = useState<"idle" | "busy" | "none" | "offline">("idle");
  const [retry, setRetry] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const picked = useRef<string | null>(null);   // the name a pick put in the box: not a new search
  const id = useId();
  const local = !approximate || q === picked.current ? [] : gazetteerHits(q, s.approx);
  const pin = q === picked.current ? null : coordinatePlace(q, s.pin);
  const hits = pin ? [pin] : merge(local, results).slice(0, 8);
  const keyOf = (place: Place) => `${place.name}-${place.lat},${place.lon}`;
  const active = Math.max(0, hits.findIndex((place) => keyOf(place) === activeKey));
  const expanded = open && hits.length > 0;
  const showMessage = open && !hits.length && state !== "idle";
  useEffect(() => { if (autoFocus) input.current?.focus(); }, [autoFocus]);

  // Type-ahead: wait until typing pauses, then search (no more than one request at a time).
  useEffect(() => {
    if (q.trim().length < 3) return;
    // A picked place's name is not searched again: that answer would reopen the list over the menu.
    if (q === picked.current || coordinatePlace(q)) return;
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      setState("busy");
      searchPlaces(q.trim(), { signal: ctrl.signal, approxWord: s.approx, approximate,
        onResults: setResults })
        .then((r) => {
          if (ctrl.signal.aborted) return;
          setResults(r.hits);
          setState(r.hits.length ? "idle" : r.online ? "none" : "offline");
        })
        .catch(() => { if (!ctrl.signal.aborted) setState("offline"); });
    }, 300);
    return () => { clearTimeout(t); ctrl.abort(); };
  }, [q, s.approx, retry, approximate]);

  const pick = (p: Place) => {
    picked.current = p.name;
    setQ(p.name);
    setResults([]);
    setState("idle");
    setOpen(false);
    onPicked(p);
  };

  const highlight = (index: number) => {
    setOpen(true);
    setActiveKey(keyOf(hits[index]));
    requestAnimationFrame(() => document.getElementById(`${id}-${index}`)?.scrollIntoView({ block: "nearest" }));
  };

  return (
    <div className={`relative w-full ${big ? "max-w-[560px]" : ""}`} role="search"
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <label className={inline ? "mb-1 block text-xs font-semibold text-ink-2" : "sr-only"} htmlFor={id}>{label ?? s.label}</label>
      <div className={`place-search-field flex items-center gap-2 rounded-inner border px-3 transition-colors focus-within:border-accent-hi focus-within:bg-paper ${big ? "border-rule bg-paper px-4 shadow-[var(--shadow-card)]" : "border-rule bg-paper-2"}`}>
        <svg viewBox="0 0 24 24" className={`${big ? "h-5 w-5" : "h-4 w-4"} shrink-0 text-muted`} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
          <circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" />
        </svg>
        <input ref={input} id={id} type="search" value={q} placeholder={placeholder ?? s.ph} autoComplete="off" role="combobox"
          aria-expanded={expanded} aria-controls={expanded ? `${id}-list` : undefined} aria-autocomplete="list"
          aria-activedescendant={expanded && hits[active] ? `${id}-${active}` : undefined}
          onChange={(e) => {
            picked.current = null;
            setQ(e.target.value);
            setResults([]);
            setActiveKey(undefined);
            setState("idle");
            setOpen(true);
          }} onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" && hits.length) { e.preventDefault(); highlight(open ? Math.min(active + 1, hits.length - 1) : 0); }
            else if (e.key === "ArrowUp" && expanded) { e.preventDefault(); highlight(Math.max(active - 1, 0)); }
            else if (e.key === "Enter" && expanded && hits[active]) { e.preventDefault(); pick(hits[active]); }
            else if (e.key === "Enter" && showMessage && state === "offline") { e.preventDefault(); setRetry((n) => n + 1); }
            else if (e.key === "Escape" && open) { e.preventDefault(); setOpen(false); }
          }}
          className={`w-full bg-transparent outline-none placeholder:text-muted ${big ? "h-14 text-[17px]" : "h-9 text-[16px] sm:text-[14px]"}`} />
        {state === "busy" && <span className="h-3.5 w-3.5 shrink-0 animate-spin rounded-full border-2 border-accent border-t-transparent" aria-hidden />}
      </div>
      {(expanded || showMessage) && (
        <div className={`mt-1.5 overflow-y-auto rounded-card border border-rule bg-paper py-1.5 ${inline
          ? "max-h-[min(13rem,32dvh)] shadow-sm" : "absolute left-0 right-0 top-full z-[90] max-h-[min(23rem,50dvh)] shadow-[var(--shadow-pop)]"}`}>
          {expanded && <div id={`${id}-list`} role="listbox" aria-label={label ?? s.label}>
          {hits.map((h, i) => (
              <button key={keyOf(h)} id={`${id}-${i}`} role="option" aria-selected={i === active} type="button" tabIndex={-1}
                onMouseDown={(e) => e.preventDefault()} onMouseEnter={() => setActiveKey(keyOf(h))} onClick={() => pick(h)}
                className={`flex w-full items-start gap-3 px-3 py-2 text-left ${i === active ? "bg-paper-2" : ""}`}>
                <span className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full ${h.kind === "mcg" ? "bg-saffron-soft text-saffron-ink" : "bg-paper-3 text-ink-2"}`} aria-hidden>
                  <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    {h.kind === "mcg"
                      ? <path d="M12 3.5c-3.3 4.1-5.4 7-5.4 9.7a5.4 5.4 0 0 0 10.8 0c0-2.7-2.1-5.6-5.4-9.7Z" />
                      : <><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11Z" /><circle cx="12" cy="10" r="2.3" /></>}
                  </svg>
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-[14px] font-semibold text-ink">{h.name}</span>
                  {h.label && <span className="block truncate text-[12px] text-muted">{h.kind === "mcg"
                    ? `${h.label.replace("MCG waterlogging point", s.mcg)}${h.approximate ? ` · ${s.approx}` : ""}` : h.label}</span>}
                </span>
              </button>
          ))}
          </div>}
          {showMessage && <p role="status" className="px-3 py-2 text-[13px] text-muted">
            {state === "busy" ? s.loading : state === "none" ? s.none : s.offline}
          </p>}
          {showMessage && state !== "busy" && <div className="flex flex-wrap gap-x-4 px-3 pb-2 text-sm font-semibold text-accent">
            {onMap && <button type="button" onClick={() => { setOpen(false); onMap(); }} className="underline">{s.map}</button>}
            {state === "offline" && <button type="button" onClick={() => { input.current?.focus(); setRetry((n) => n + 1); }} className="underline">{s.retry}</button>}
          </div>}
          {expanded && (hits.some((p) => p.source) || hits.some((p) => p.kind === "mcg")) &&
            <p className="mt-1 flex flex-wrap gap-x-2 border-t border-rule px-3 pt-1.5 text-[10.5px] text-muted">
              {hits.some((p) => p.source === "osm" || p.kind === "mcg") && <span>{s.credit}</span>}
              {hits.some((p) => p.source === "overture") && <a href="https://docs.overturemaps.org/attribution/#places" target="_blank" rel="noreferrer" className="hover:underline">Overture Maps Foundation</a>}
            </p>}
        </div>
      )}
    </div>
  );
}
