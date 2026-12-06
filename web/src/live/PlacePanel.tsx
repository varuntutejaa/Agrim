// The right-hand panel for any place on the live map (searched, clicked, or your location):
// weather now and ahead (Open-Meteo, live), Agrim's forecast for the nearest scored hotspot,
// the nearest MCG waterlogging points and resident reports close by. All real data, each with its time.
import { useEffect, useMemo, useState } from "react";
import type { Lang } from "../i18n";
import type { HotspotCollection, RiskResult } from "../types";
import { type McgPoint, type Post, photoSrc } from "./api";
import { fmtDistance, metres } from "./places";
import type { Place } from "./store";
import { type Weather, fetchWeather, weatherIcon, weatherText } from "./weather";
import { SIM_DATE, SIM_LABEL, useSim } from "../sim";

const T = {
  en: {
    close: "Close", now: "Weather now", feels: "Feels like", humidity: "Humidity", rain: "Rain (last hour)", wind: "Wind",
    next: "Next 12 hours", days: "Next 3 days", updated: "Live from Open-Meteo, fetched", wxFail: "Couldn't load the weather. Try again.",
    loading: "Loading live weather…", agrim: "Agrim waterlogging forecast", nearestScored: "Nearest scored hotspot",
    next24: "Next 24 h", day2: "Day 2", made: "Forecast made", old: "old", mcg: "Nearest waterlogging points (MCG list)",
    recorded: (d: string) => `Simulator: weather recorded on ${d} (Open-Meteo archive)`,
    simForecast: (d: string) => `Simulator: Agrim's rules on the rain recorded on ${d} and the day after`,
    mcgNote: "Places MCG lists as waterlogging-prone in past monsoons. Not today's forecast.", posts: "Resident reports within 2 km (48 h)",
    noPosts: "No resident reports near here in the last 48 hours.", thisPoint: "About this point", cause: "Cause (MCG)", ward: "Ward",
    zone: "Zone", approx: "Approximate place (village or sector centre), not the exact spot.", unverified: "Unverified resident report",
    level: { red: "High", amber: "Medium", green: "Low", none: "Not scored" } as Record<string, string>, today: "Today",
  },
  hi: {
    close: "बंद करें", now: "अभी का मौसम", feels: "महसूस", humidity: "नमी", rain: "बारिश (पिछला घंटा)", wind: "हवा",
    next: "अगले 12 घंटे", days: "अगले 3 दिन", updated: "Open-Meteo से लाइव, लिया गया", wxFail: "मौसम लोड नहीं हुआ। फिर कोशिश करें।",
    loading: "लाइव मौसम लोड हो रहा है…", agrim: "अग्रिम जलभराव पूर्वानुमान", nearestScored: "सबसे पास का स्कोर वाला हॉटस्पॉट",
    next24: "अगले 24 घंटे", day2: "दूसरा दिन", made: "पूर्वानुमान बना", old: "पुराना", mcg: "सबसे पास की जलभराव जगहें (MCG सूची)",
    recorded: (d: string) => `सिम्युलेटर: ${d} को दर्ज मौसम (Open-Meteo आर्काइव)`,
    simForecast: (d: string) => `सिम्युलेटर: ${d} और अगले दिन दर्ज बारिश पर अग्रिम के नियम`,
    mcgNote: "पिछले मानसून में MCG की सूची वाली जलभराव जगहें। आज का पूर्वानुमान नहीं।", posts: "2 किमी के अंदर लोगों की रिपोर्ट (48 घंटे)",
    noPosts: "पिछले 48 घंटों में यहाँ पास कोई रिपोर्ट नहीं।", thisPoint: "इस जगह के बारे में", cause: "कारण (MCG)", ward: "वार्ड",
    zone: "ज़ोन", approx: "अनुमानित जगह (गाँव या सेक्टर का केंद्र), सटीक जगह नहीं।", unverified: "बिना जाँची रिपोर्ट",
    level: { red: "ज़्यादा", amber: "मध्यम", green: "कम", none: "स्कोर नहीं" } as Record<string, string>, today: "आज",
  },
};
const LEVEL_DOT: Record<string, string> = { red: "bg-dot-red", amber: "bg-dot-amber", green: "bg-dot-green" };

const hhmm = (iso: string) => iso.slice(11, 16);
const fmtIst = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const dayName = (d: string, lang: Lang, today: string, sim: boolean) =>
  d === (sim ? SIM_DATE : new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })) ? today
    : new Date(`${d}T12:00:00+05:30`).toLocaleDateString(lang === "hi" ? "hi-IN" : "en-IN", { weekday: "short", day: "numeric", month: "short" });

export default function PlacePanel({ place, lang, risk, hotspots, mcg, posts, onClose, onPick }: {
  place: Place; lang: Lang; risk: RiskResult | null; hotspots: HotspotCollection | null; mcg: McgPoint[]; posts: Post[];
  onClose: () => void; onPick: (p: Place) => void;
}) {
  const s = T[lang];
  const [wx, setWx] = useState<Weather | null>(null);
  const [wxErr, setWxErr] = useState(false);
  const sim = useSim();

  useEffect(() => {
    const ctrl = new AbortController();
    setWx(null); setWxErr(false);
    fetchWeather(place.lat, place.lon, ctrl.signal).then(setWx).catch((e) => { if (e.name !== "AbortError") setWxErr(true); });
    return () => ctrl.abort();
  }, [place.lat, place.lon, sim]);

  const nearestMcg = useMemo(() => mcg.map((p) => ({ p, d: metres(place.lat, place.lon, p.lat, p.lon) }))
    .filter((x) => !(place.kind === "mcg" && x.p.id === place.ref)).sort((a, b) => a.d - b.d).slice(0, 3), [mcg, place]);
  const scored = useMemo(() => {
    if (!risk || !hotspots) return null;
    const at = new Map(hotspots.features.map((f) => [f.properties.id, f.geometry.coordinates]));
    let best: { h: (typeof risk.hotspots)[number]; d: number } | null = null;
    for (const h of risk.hotspots) {
      const c = at.get(h.id);
      if (!h.scored || !c) continue;
      const d = metres(place.lat, place.lon, c[1], c[0]);
      if (!best || d < best.d) best = { h, d };
    }
    return best;
  }, [risk, hotspots, place]);
  const sh = scored && scored.h.scored ? scored.h : null;     // the nearest hotspot, when it is scored
  const since = Date.now() - 48 * 3600_000;
  const nearPosts = posts.filter((p) => new Date(p.created_at).getTime() >= since && metres(place.lat, place.lon, p.lat, p.lon) <= 2000);
  const thisMcg = place.kind === "mcg" ? mcg.find((p) => p.id === place.ref) : undefined;
  const thisPost = place.kind === "community" ? posts.find((p) => p.id === place.ref) : undefined;
  const ageH = risk ? (Date.now() - new Date(risk.meta.generated_at).getTime()) / 3.6e6 : null;

  return (
    <aside aria-label={place.name} className="absolute bottom-4 right-4 top-4 z-20 flex w-[400px] flex-col overflow-hidden rounded-card border border-rule bg-paper shadow-xl">
      <header className="flex items-start gap-3 border-b border-rule px-4 py-3">
        <div className="min-w-0">
          <h2 className="text-[18px] font-bold leading-tight text-accent">{place.name}</h2>
          <p className="mt-0.5 text-[12.5px] text-ink-2">{place.label !== place.name ? place.label : ""}</p>
          <p className="font-mono text-[11.5px] text-muted">{place.lat.toFixed(5)}, {place.lon.toFixed(5)}</p>
        </div>
        <button type="button" className="btn btn--sm ml-auto shrink-0" onClick={onClose}>{s.close}</button>
      </header>

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4 text-[14px]">
        {(thisMcg || thisPost) && (
          <section className="rounded-inner bg-paper-2 px-3 py-2.5">
            <h3 className="text-[12px] font-bold uppercase tracking-wide text-muted">{s.thisPoint}</h3>
            {thisMcg && (
              <dl className="mt-1 space-y-0.5 text-[13px]">
                {thisMcg.cause && <div><dt className="inline text-muted">{s.cause}: </dt><dd className="inline">{thisMcg.cause}</dd></div>}
                {thisMcg.landmark && thisMcg.landmark !== thisMcg.name && <div className="text-ink-2">{thisMcg.landmark}</div>}
                <div className="text-muted">{[thisMcg.ward && `${s.ward} ${thisMcg.ward}`, thisMcg.zone && `${s.zone} ${thisMcg.zone}`].filter(Boolean).join(" · ")}</div>
                {thisMcg.gps_status === "approximate" && <div className="text-[12px] font-semibold text-saffron-ink">{s.approx}</div>}
              </dl>
            )}
            {thisPost && (
              <div className="mt-1 space-y-1.5">
                <img src={photoSrc(thisPost.photo_url)} alt="" className="max-h-48 w-full rounded-inner object-cover" />
                <p className="text-[13.5px]">{thisPost.note}</p>
                <p className="text-[12px] text-muted">{s.unverified} · {thisPost.display_name} · {fmtIst(thisPost.created_at)}</p>
              </div>
            )}
          </section>
        )}

        <section>
          <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.now}</h3>
          {!wx && !wxErr && <p className="mt-2 text-muted">{s.loading}</p>}
          {wxErr && <p className="mt-2 font-semibold text-risk-red">{s.wxFail}</p>}
          {wx && (
            <>
              <div className="mt-2 flex items-center gap-3">
                <span className="text-[40px] leading-none" aria-hidden>{weatherIcon(wx.now.code)}</span>
                <div>
                  <p className="text-[30px] font-bold leading-none tabular-nums">{Math.round(wx.now.temp)}°C</p>
                  <p className="mt-0.5 text-[14px] font-semibold">{weatherText(wx.now.code, lang)}</p>
                </div>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-[13px] tabular-nums">
                <div><dt className="inline text-muted">{s.feels} </dt><dd className="inline font-semibold">{Math.round(wx.now.feels)}°C</dd></div>
                <div><dt className="inline text-muted">{s.humidity} </dt><dd className="inline font-semibold">{wx.now.humidity}%</dd></div>
                <div><dt className="inline text-muted">{s.rain} </dt><dd className="inline font-semibold">{wx.now.precip} mm</dd></div>
                <div><dt className="inline text-muted">{s.wind} </dt><dd className="inline font-semibold">{Math.round(wx.now.wind)} km/h</dd></div>
              </dl>
              <h4 className="mt-4 text-[12.5px] font-bold text-ink-2">{s.next}</h4>
              <ol className="mt-1.5 grid grid-cols-6 gap-1 text-center text-[11.5px] tabular-nums">
                {wx.hours.map((h) => (
                  <li key={h.time} className="rounded-inner bg-paper-2 px-0.5 py-1">
                    <span className="block text-muted">{hhmm(h.time)}</span>
                    <span className="block text-[15px]" aria-hidden>{weatherIcon(h.code)}</span>
                    <span className="block font-semibold">{Math.round(h.temp)}°</span>
                    <span className="block text-accent">{h.prob ?? "–"}%</span>
                  </li>
                ))}
              </ol>
              <h4 className="mt-4 text-[12.5px] font-bold text-ink-2">{s.days}</h4>
              <ul className="mt-1 divide-y divide-rule text-[13px] tabular-nums">
                {wx.days.map((d) => (
                  <li key={d.date} className="flex items-center gap-2 py-1.5">
                    <span className="w-24 shrink-0">{dayName(d.date, lang, s.today, sim)}</span>
                    <span aria-hidden>{weatherIcon(d.code)}</span>
                    <span className="min-w-0 flex-1 truncate text-ink-2">{weatherText(d.code, lang)}</span>
                    <span className="font-semibold">{Math.round(d.tmax)}° / {Math.round(d.tmin)}°</span>
                    <span className="w-20 text-right text-accent">{d.precip} mm{d.prob !== null ? ` · ${d.prob}%` : ""}</span>
                  </li>
                ))}
              </ul>
              <p className={`mt-2 text-[11px] ${wx.recorded ? "font-semibold text-saffron-ink" : "text-muted"}`}>
                {wx.recorded ? s.recorded(SIM_LABEL[lang]) : `${s.updated} ${fmtIst(wx.fetchedAt)} IST`}
              </p>
            </>
          )}
        </section>

        <section>
          <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.agrim}</h3>
          {scored ? (
            <div className="mt-2 rounded-inner border border-rule px-3 py-2.5">
              <button type="button" className="text-left font-semibold text-accent hover:underline"
                onClick={() => { const c = hotspots?.features.find((f) => f.properties.id === scored.h.id)?.geometry.coordinates;
                  if (c) onPick({ name: scored.h.name, label: scored.h.name, lat: c[1], lon: c[0], kind: "agrim", ref: scored.h.id }); }}>
                {scored.h.name}
              </button>
              <span className="text-[12.5px] text-muted"> · {s.nearestScored}, {fmtDistance(scored.d)}</span>
              {sh && (
                <div className="mt-1.5 flex gap-4 text-[13px]">
                  {(["next_24h", "day_2"] as const).map((w) => (
                    <span key={w} className="inline-flex items-center gap-1.5">
                      <span className={`inline-block h-2.5 w-2.5 rounded-full ${LEVEL_DOT[sh.windows[w].level] ?? "bg-muted"}`} aria-hidden />
                      {w === "next_24h" ? s.next24 : s.day2}: <b>{s.level[sh.windows[w].level] ?? s.level.none}</b>
                    </span>
                  ))}
                </div>
              )}
              {sh && sh.windows.next_24h.drivers.length > 0 && (
                <p className="mt-1 text-[12px] text-ink-2">{sh.windows.next_24h.drivers.slice(0, 2).join(" · ")}</p>
              )}
              {risk && sim && <p className="mt-1.5 text-[11.5px] font-semibold text-saffron-ink">{s.simForecast(SIM_LABEL[lang])}</p>}
              {risk && !sim && (
                <p className={`mt-1.5 text-[11.5px] ${ageH !== null && ageH > 12 ? "font-semibold text-saffron-ink" : "text-muted"}`}>
                  {s.made} {fmtIst(risk.meta.generated_at)} IST{ageH !== null && ageH > 12 ? ` (${Math.round(ageH)} h ${s.old})` : ""}
                </p>
              )}
            </div>
          ) : <p className="mt-2 text-muted">–</p>}
        </section>

        <section>
          <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.mcg}</h3>
          <ul className="mt-1.5 space-y-1.5">
            {nearestMcg.map(({ p, d }) => (
              <li key={p.id}>
                <button type="button" className="text-left text-[13.5px] font-semibold text-accent hover:underline"
                  onClick={() => onPick({ name: p.name, label: p.landmark || p.name, lat: p.lat, lon: p.lon, kind: "mcg", ref: p.id })}>{p.name}</button>
                <span className="text-[12.5px] text-muted"> · {fmtDistance(d)}{p.cause ? ` · ${p.cause}` : ""}</span>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[11.5px] text-muted">{s.mcgNote}</p>
        </section>

        <section>
          <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.posts}</h3>
          {nearPosts.length === 0 ? <p className="mt-1.5 text-[13px] text-muted">{s.noPosts}</p> : (
            <ul className="mt-1.5 space-y-2">
              {nearPosts.slice(0, 5).map((p) => (
                <li key={p.id} className="flex gap-2">
                  <img src={photoSrc(p.photo_url)} alt="" className="h-12 w-12 shrink-0 rounded-inner object-cover" loading="lazy" />
                  <div className="min-w-0 text-[13px]">
                    <p className="line-clamp-2">{p.note}</p>
                    <p className="text-[11.5px] text-muted">{fmtIst(p.created_at)} · {fmtDistance(metres(place.lat, place.lon, p.lat, p.lon))}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </aside>
  );
}
