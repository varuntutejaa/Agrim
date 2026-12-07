import { useState } from "react";
import PlaceSearch from "../components/PlaceSearch";
import { type WindowKey, WINDOWS, windowName } from "../engine";
import type { Lang } from "../i18n";
import { metres } from "./places";
import type { Place, Trip, TripRoute } from "./store";

export type StopKey = "from" | "to";
export type RouteStops = Record<StopKey, Place | null>;

export const ROUTE_TEXT = {
  en: {
    title: "Plan a drive", from: "Start", to: "Destination", fromHint: "Search a starting point", toHint: "Search a destination",
    close: "Close route planner", swap: "Swap start and destination", locate: "Use my location", locating: "Finding your location…",
    locationError: "Couldn't get your location. Search for an address or set the start on the map.",
    pin: (stop: string) => `Set ${stop.toLowerCase()} on map`,
    adjust: (stop: string) => `Adjust ${stop.toLowerCase()} pin`,
    change: (stop: string) => `Change ${stop.toLowerCase()}`,
    pick: (stop: string) => `Set ${stop.toLowerCase()}`,
    pickHelp: "Tap the map or move it to position the pin at the road entrance.",
    confirm: "Confirm pin", cancel: "Cancel", dropped: "Dropped pin", approx: "Approximate location",
    choose: "Select a place or set a pin for each stop.", show: "Find routes", busy: "Finding routes…",
    routes: "Route options", showMap: "Show map", edit: "Edit trip", via: "Via", recommended: "Recommended",
    min: "min", km: "km", riskWindow: "When are you leaving?", noRisk: "Risk data unavailable",
    noFlag: "No moderate or higher risk flagged", riskCount: (n: number) => `${n} risk point${n === 1 ? "" : "s"} flagged`,
    unchecked: (n: number) => `${n} unassessed`, reports: (n: number) => `${n} resident report${n === 1 ? "" : "s"}`,
    flooded: (n: number) => `${n} resident report${n === 1 ? "" : "s"} of flooding on this route`,
    avoids: "Avoids the reported flooding", reportAt: "Reported", verified: "verified by MCG",
    snap: (stop: string, m: number) => `${stop}: driving route joins the road ${m} m from your pin.`,
    noTraffic: "no traffic",
    note: "Drive times are free-flow: no traffic, signals or waterlogging delay, so the real drive usually takes longer. Risk covers listed waterlogging points and residents' reports from the last 48 h.",
    same: "Choose a different destination.", failed: "Couldn't find a route. Try again.",
  },
  hi: {
    title: "यात्रा का रास्ता", from: "शुरुआत", to: "मंज़िल", fromHint: "शुरुआती जगह खोजें", toHint: "मंज़िल खोजें",
    close: "रास्ते की योजना बंद करें", swap: "शुरुआत और मंज़िल बदलें", locate: "मेरी लोकेशन", locating: "आपकी लोकेशन खोज रहे हैं…",
    locationError: "लोकेशन नहीं मिली। पता खोजें या नक्शे पर शुरुआती जगह चुनें।",
    pin: (stop: string) => `${stop} नक्शे पर चुनें`,
    adjust: (stop: string) => `${stop} का पिन बदलें`,
    change: (stop: string) => `${stop} बदलें`,
    pick: (stop: string) => `${stop} चुनें`,
    pickHelp: "नक्शे पर टैप करें या उसे खिसकाकर सड़क के प्रवेश पर पिन रखें।",
    confirm: "पिन तय करें", cancel: "रद्द करें", dropped: "चुना गया पिन", approx: "अनुमानित जगह",
    choose: "दोनों जगहों के लिए कोई जगह चुनें या पिन लगाएँ।", show: "रास्ते खोजें", busy: "रास्ते खोज रहे हैं…",
    routes: "रास्तों के विकल्प", showMap: "नक्शा दिखाएँ", edit: "यात्रा बदलें", via: "होकर", recommended: "सुझाया गया",
    min: "मिनट", km: "किमी", riskWindow: "आप कब निकलेंगे?", noRisk: "जोखिम की जानकारी उपलब्ध नहीं",
    noFlag: "मध्यम या ज़्यादा जोखिम दर्ज नहीं", riskCount: (n: number) => `${n} जोखिम वाली जगहें`,
    unchecked: (n: number) => `${n} बिना आकलन`, reports: (n: number) => `${n} निवासी रिपोर्ट`,
    flooded: (n: number) => `इस रास्ते पर जलभराव की ${n} निवासी रिपोर्ट`,
    avoids: "रिपोर्ट किए गए जलभराव से बचता है", reportAt: "रिपोर्ट", verified: "MCG द्वारा जाँची गई",
    snap: (stop: string, m: number) => `${stop} पर गाड़ी का रास्ता पिन से ${m} मीटर दूर सड़क से जुड़ता है।`,
    noTraffic: "बिना ट्रैफ़िक",
    note: "समय खाली सड़क का है: ट्रैफ़िक, सिग्नल या जलभराव की देरी शामिल नहीं, इसलिए असल में ज़्यादा समय लगता है। जोखिम सूचीबद्ध जलभराव स्थलों और पिछले 48 घंटों की निवासी रिपोर्टों पर है।",
    same: "दूसरी मंज़िल चुनें।", failed: "रास्ता नहीं मिला। फिर कोशिश करें।",
  },
};

const ICONS = {
  close: <path d="m6 6 12 12M18 6 6 18" />,
  swap: <path d="M8 19V5m-4 4 4-4 4 4m4-4v14m-4-4 4 4 4-4" />,
  pin: <><path d="M19 10c0 5-7 10-7 10S5 15 5 10a7 7 0 0 1 14 0Z" /><circle cx="12" cy="10" r="2.25" /></>,
  locate: <><circle cx="12" cy="12" r="7" /><circle cx="12" cy="12" r="2.5" /><path d="M12 2v3m0 14v3M2 12h3m14 0h3" /></>,
  car: <><path d="m5 11 2-5h10l2 5m-14 6v2m14-2v2M5 11h14a2 2 0 0 1 2 2v4H3v-4a2 2 0 0 1 2-2Zm2 3h1m8 0h1" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  chevron: <path d="m9 5 7 7-7 7" />,
  map: <path d="m9 4-6 3v13l6-3 6 3 6-3V4l-6 3-6-3Zm0 0v13m6-10v13" />,
  layers: <path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5" />,
};

export function RouteIcon({ name, className = "h-5 w-5" }: { name: keyof typeof ICONS; className?: string }) {
  return <svg aria-hidden viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">{ICONS[name]}</svg>;
}

type Props = {
  lang: Lang; stops: RouteStops; busy: boolean; locating: boolean; error: string | null;
  trip: Trip | null; selected: TripRoute | undefined; expanded: boolean; sim: boolean; win: WindowKey; pinReady: boolean;
  onStop: (key: StopKey, place: Place | null) => void; onPin: (key: StopKey) => void;
  onSwap: () => void; onLocate: () => void; onRun: () => void; onEdit: () => void;
  onSelect: (id: number) => void; onExpand: (expanded: boolean) => void; onClose: () => void;
  onWindow: (window: WindowKey) => void;
};

const keys = ["from", "to"] as const;

export default function RoutePlanner({ lang, stops, busy, locating, error, trip, selected, expanded, sim, win, pinReady,
  onStop, onPin, onSwap, onLocate, onRun, onEdit, onSelect, onExpand, onClose, onWindow }: Props) {
  const s = ROUTE_TEXT[lang];
  const [focus, setFocus] = useState<StopKey | null>(null);

  return (
    <section aria-labelledby="route-title" className="route-surface route-planner absolute inset-x-0 bottom-0 z-20 flex max-h-[57%] flex-col rounded-t-[22px] border border-rule bg-paper shadow-[var(--shadow-pop)] lg:inset-x-auto lg:bottom-auto lg:left-4 lg:top-[68px] lg:max-h-[calc(100%-92px)] lg:w-[372px] lg:rounded-[18px]">
      <div className="shrink-0 border-b border-rule px-4 pb-3 pt-2.5 lg:pt-4">
        <div className="mx-auto mb-2 h-1 w-9 rounded-full bg-rule lg:hidden" aria-hidden />
        <div className="flex items-center gap-2.5">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent"><RouteIcon name="car" /></span>
          <h2 id="route-title" className="min-w-0 grow text-[17px] font-bold text-ink">{trip ? s.routes : s.title}</h2>
          {trip && <div className="lg:hidden"><button type="button" className="route-text-button" aria-expanded={expanded}
            onClick={() => onExpand(!expanded)}>{expanded ? s.showMap : s.routes}</button></div>}
          <button type="button" className="route-icon-button" aria-label={s.close} onClick={onClose}><RouteIcon name="close" /></button>
        </div>
      </div>

      {trip && selected ? (
        <>
          <div className={`min-h-0 overflow-y-auto overscroll-contain px-4 py-3 ${expanded ? "" : "hidden lg:block"}`}>
            <div className="mb-3 flex items-center justify-between gap-2">
              <div className="min-w-0 text-[13px]">
                <p className="truncate font-semibold text-ink">{trip.from.label}</p>
                <p className="truncate text-muted">→ {trip.to.label}</p>
              </div>
              <button type="button" className="route-text-button shrink-0" onClick={onEdit}>{s.edit}</button>
            </div>
            <p className="mb-2 text-xs font-semibold text-muted">{windowName(trip.window, sim, lang)}</p>
            <ul className="space-y-2">
              {[...trip.routes].sort((a, b) => Number(b.recommended) - Number(a.recommended)).map((route) => {
                const active = route.id === selected.id;
                return (
                  <li key={route.id}>
                    <button type="button" className="route-choice w-full text-left" aria-pressed={active} onClick={() => onSelect(route.id)}>
                      <span className="flex items-center justify-between gap-2">
                        <span className="flex flex-wrap items-baseline gap-x-2">
                          <strong className="text-[20px] leading-tight">{route.eta_min} {s.min}</strong>
                          <span className="text-[13px] text-muted">{route.distance_km} {s.km} · {s.noTraffic}</span>
                        </span>
                        {route.recommended && trip.available && <span className="rounded-full bg-accent-soft px-2 py-1 text-[11px] font-bold text-accent">{s.recommended}</span>}
                        {active && <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-accent text-white"><RouteIcon name="check" className="h-3.5 w-3.5" /></span>}
                      </span>
                      <span className="mt-1 block truncate text-[13px] text-ink-2">{s.via} {route.summary}</span>
                      <span className={`mt-1 block text-xs font-semibold ${!trip.available || route.flagged.length ? "text-saffron-ink" : "text-ink-2"}`}>
                        {!trip.available ? s.noRisk : route.flagged.length ? s.riskCount(route.flagged.length) : s.noFlag}
                      </span>
                      {route.reports.length > 0 ? (
                        <span className="mt-1 flex items-center gap-1.5 text-xs font-semibold text-[#a21caf]">
                          <i className="inline-block h-2.5 w-2.5 shrink-0 rounded-full bg-[#d946ef]" aria-hidden />{s.flooded(route.reports.length)}
                        </span>
                      ) : route.recommended && trip.routes.some((o) => o.reports.length > 0) && (
                        <span className="mt-1 block text-xs font-semibold text-accent">✓ {s.avoids}</span>
                      )}
                    </button>
                    {active && <RouteDetail route={route} trip={trip} lang={lang} onPin={onPin} />}
                  </li>
                );
              })}
            </ul>
            <p className="mt-3 text-xs leading-relaxed text-muted">{s.note}</p>
          </div>
          {!expanded && <div className="flex min-h-14 items-center justify-between gap-3 px-4 pb-2 pt-1 text-[13px] lg:hidden">
            <span className="min-w-0 truncate text-muted"><strong className="mr-2 text-[17px] text-ink">{selected.eta_min} {s.min}</strong>{selected.distance_km} {s.km} · {s.noTraffic} · {selected.summary}</span>
            <button type="button" onClick={onEdit} className="route-text-button shrink-0">{s.edit}</button>
          </div>}
        </>
      ) : (
        <div className="min-h-0 overflow-y-auto overscroll-contain px-4 py-3">
          <form aria-busy={busy} className="space-y-3" onSubmit={(e) => { e.preventDefault(); onRun(); }}>
            <div className="space-y-2">
              {keys.map((key) => {
                const place = stops[key];
                return (
                  <div key={key} className="grid grid-cols-[20px_minmax(0,1fr)_40px] items-start gap-2">
                    <span aria-hidden className={`route-stop-dot mt-7 ${key === "to" ? "route-stop-destination" : ""}`} />
                    {place ? (
                      <div className="min-w-0">
                        <p className="mb-1 text-xs font-semibold text-ink-2">{s[key]}</p>
                        <button type="button" className="route-stop-field w-full min-w-0 text-left" aria-label={s.change(s[key])} disabled={busy}
                          onClick={() => { setFocus(key); onStop(key, null); }}>
                          <span className="min-w-0 grow">
                            <span className="block truncate text-[13.5px] font-semibold">{place.name}</span>
                            {(place.label || place.approximate) && <span className="block truncate text-xs text-muted">{place.approximate ? s.approx : place.label}</span>}
                          </span>
                          <RouteIcon name="chevron" className="h-4 w-4 shrink-0 text-muted" />
                        </button>
                      </div>
                    ) : (
                      <PlaceSearch lang={lang} inline autoFocus={focus === key} label={s[key]} placeholder={key === "from" ? s.fromHint : s.toHint}
                        onMap={pinReady ? () => onPin(key) : undefined}
                        onPicked={(hit) => {
                          setFocus(key === "from" && !stops.to ? "to" : null);
                          onStop(key, hit);
                        }} />
                    )}
                    <button type="button" className="route-icon-button mt-5" aria-label={place ? s.adjust(s[key]) : s.pin(s[key])}
                      title={place ? s.adjust(s[key]) : s.pin(s[key])} disabled={busy || !pinReady} onClick={() => onPin(key)}><RouteIcon name="pin" /></button>
                  </div>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <button type="button" className="route-text-button" onClick={onLocate} disabled={busy || locating}>
                <RouteIcon name="locate" className="h-4 w-4" />{locating ? s.locating : s.locate}
              </button>
              <button type="button" className="route-icon-button" aria-label={s.swap} title={s.swap}
                disabled={busy || !stops.from || !stops.to} onClick={onSwap}><RouteIcon name="swap" /></button>
            </div>
            <div role="group" aria-label={s.riskWindow} className="flex gap-1 rounded-xl bg-paper-2 p-1">
              {WINDOWS.map((key) => (
                <button key={key} type="button" className="route-window min-h-9 flex-1" aria-pressed={win === key} disabled={busy}
                  onClick={() => onWindow(key)}>{windowName(key, sim, lang)}</button>
              ))}
            </div>
            {error && <p role="alert" className="rounded-xl bg-saffron-soft px-3 py-2 text-[13px] text-saffron-ink">{error}</p>}
            <button type="submit" className="btn btn--primary min-h-11 w-full rounded-xl" disabled={busy || locating || !stops.from || !stops.to}>
              {busy ? s.busy : s.show}
            </button>
            {(!stops.from || !stops.to) && <p className="text-xs leading-relaxed text-muted">{s.choose}</p>}
          </form>
        </div>
      )}
    </section>
  );
}

function RouteDetail({ route, trip, lang, onPin }: { route: TripRoute; trip: Trip; lang: Lang; onPin: Props["onPin"] }) {
  const s = ROUTE_TEXT[lang];
  return (
    <div className="space-y-1.5 px-2 pt-1.5 text-xs leading-relaxed text-muted">
      {!!route.flagged.length && <p>{route.flagged.map((point) => point.name).slice(0, 3).join(" · ")}</p>}
      {route.reports.map((p) => (
        <p key={p.id ?? p.name} className="rounded-lg bg-[#fdf4ff] px-2 py-1.5 text-[#86198f]">
          <b>{s.reportAt}: {p.name}</b>{p.verified ? ` · ${s.verified}` : ""} · {p.distance_m} m
        </p>
      ))}
      {route.unassessed.length > 0 && <p>{s.unchecked(route.unassessed.length)}</p>}
      {keys.map((key) => {
        const snap = key === "from" ? route.geometry[0] : route.geometry.at(-1);
        if (!snap) return null;
        const pin = trip[key];
        const distance = Math.round(metres(pin.lat, pin.lon, snap[1], snap[0]));
        return distance >= 35 && (
          <p key={key} className="rounded-lg bg-saffron-soft px-2 py-1.5 text-saffron-ink">
            {s.snap(s[key], distance)}{" "}
            <button type="button" className="min-h-8 font-bold underline underline-offset-2" onClick={() => onPin(key)}>{s.adjust(s[key])}</button>
          </p>
        );
      })}
    </div>
  );
}
