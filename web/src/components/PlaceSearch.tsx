// Search a place in Gurugram from the top bar. Picking one opens the Map with that place's
// live weather, Agrim's forecast near it and the nearest waterlogging points on the right.
import { useEffect, useRef, useState } from "react";
import type { Lang } from "../i18n";
import { searchPlaces } from "../live/places";
import { type Place, setPlace } from "../live/store";

const T = {
  en: { label: "Search a place in Gurugram", ph: "Search a place, road, village or sector…",
    none: "Not on OpenStreetMap. Try the nearby road, village or sector, or click the spot on the map.", fail: "Search isn't answering. Try again." },
  hi: { label: "गुरुग्राम में जगह खोजें", ph: "जगह, सड़क, गाँव या सेक्टर खोजें…",
    none: "OpenStreetMap में नहीं मिली। पास की सड़क, गाँव या सेक्टर खोजें, या नक्शे पर उस जगह क्लिक करें।", fail: "खोज जवाब नहीं दे रही। फिर कोशिश करें।" },
};

export default function PlaceSearch({ lang, onPicked, size = "md" }: { lang: Lang; onPicked: () => void; size?: "md" | "lg" }) {
  const big = size === "lg";
  const s = T[lang];
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [state, setState] = useState<"idle" | "busy" | "none" | "fail">("idle");
  const wrap = useRef<HTMLDivElement>(null);
  const picked = useRef<string | null>(null);   // the name a pick put in the box: not a new search

  // Type-ahead: wait until typing pauses, then ask Photon (no more than one request at a time).
  useEffect(() => {
    if (q.trim().length < 3) { setHits([]); setState("idle"); return; }
    // A picked place's name is not searched again: that answer would reopen the list over the menu.
    if (q === picked.current) return;
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      setState("busy");
      searchPlaces(q.trim(), ctrl.signal)
        .then((h) => { setHits(h); setActive(0); setState(h.length ? "idle" : "none"); setOpen(true); })
        .catch((e) => { if (e.name !== "AbortError") setState("fail"); });
    }, 350);
    return () => { clearTimeout(t); ctrl.abort(); };
  }, [q]);

  useEffect(() => {
    const out = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", out);
    return () => document.removeEventListener("mousedown", out);
  }, []);

  const pick = (p: Place) => {
    setPlace(p);
    picked.current = p.name;
    setQ(p.name);
    setOpen(false);
    onPicked();
  };

  return (
    <div ref={wrap} className={`relative w-full ${big ? "max-w-[560px]" : "max-w-[460px]"}`} role="search">
      <label className="sr-only" htmlFor={big ? "hero-search" : "place-search"}>{s.label}</label>
      <div className={`flex items-center gap-2 rounded-full border px-3 focus-within:border-accent focus-within:bg-paper ${big ? "border-accent/40 bg-paper px-4 shadow-md" : "border-rule bg-paper-2"}`}>
        <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-muted" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
          <circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" />
        </svg>
        <input id={big ? "hero-search" : "place-search"} type="search" value={q} placeholder={s.ph} autoComplete="off" role="combobox"
          aria-expanded={open && hits.length > 0} aria-controls="place-search-list"
          onChange={(e) => { picked.current = null; setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
            else if (e.key === "Enter" && hits[active]) { e.preventDefault(); pick(hits[active]); }
            else if (e.key === "Escape") setOpen(false);
          }}
          className={`w-full bg-transparent outline-none ${big ? "h-14 text-[17px]" : "h-10 text-[14px]"}`} />
        {state === "busy" && <span className="h-3 w-3 shrink-0 animate-spin rounded-full border-2 border-accent border-t-transparent" aria-hidden />}
      </div>
      {open && (hits.length > 0 || state === "none" || state === "fail") && (
        <ul id="place-search-list" role="listbox" className="absolute left-0 right-0 top-12 z-[70] max-h-80 overflow-y-auto rounded-card border border-rule bg-paper py-1 shadow-xl">
          {hits.map((h, i) => (
            <li key={`${h.lat},${h.lon},${i}`} role="option" aria-selected={i === active}>
              <button type="button" onMouseEnter={() => setActive(i)} onClick={() => pick(h)}
                className={`block w-full px-3 py-2 text-left ${i === active ? "bg-accent-soft" : ""}`}>
                <span className="block text-[14px] font-semibold">{h.name}</span>
                <span className="block truncate text-[12px] text-muted">{h.label}</span>
              </button>
            </li>
          ))}
          {state === "none" && <li className="px-3 py-2 text-[13px] text-muted">{s.none}</li>}
          {state === "fail" && <li className="px-3 py-2 text-[13px] text-risk-red">{s.fail}</li>}
          <li className="border-t border-rule px-3 pt-1.5 text-[10.5px] text-muted">Search: Photon · © OpenStreetMap contributors</li>
        </ul>
      )}
    </div>
  );
}
