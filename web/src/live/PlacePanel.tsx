// The right-hand panel for any place on the live map (an MCG point, a search, a click, your location):
// the flood risk from the MCG risk engine (an MCG point's own card, or the points near any other place),
// the weather now and ahead (Open-Meteo, live; in simulator mode IMD gauge rain), and resident reports
// close by. All real data, each with its time.
import { useEffect, useMemo, useState } from "react";
import type { Lang } from "../i18n";
import { pointHref } from "../route";
import { type EngineView, type Row, type WindowKey, COLOR, RANK, byMcgId, label } from "../engine";
import { McgTag } from "../components/ui";
import { type McgPoint, type Post, photoSrc } from "./api";
import { fmtDistance, metres } from "./places";
import RiskCard, { Status } from "./RiskCard";
import type { Place } from "./store";
import { type Weather, fetchWeather, weatherIcon, weatherText } from "./weather";
import { SIM_DATE, SIM_LABEL, simNow, useSim } from "../sim";

const NEAR_M = 1500;   // "flood risk near here": MCG points within this distance

const T = {
  en: {
    info: "See what goes into this spot’s risk",
    close: "Close", now: "Weather now", feels: "Feels like", humidity: "Humidity", rain: "Rain (last hour)", wind: "Wind",
    next: "Next 12 hours", days: "Next 3 days", updated: "Live from Open-Meteo, fetched", wxFail: "Couldn't load the weather.",
    retry: "Try again", loading: "Loading live weather…",
    recorded: (d: string, prov: boolean) => `Replay of ${d}: rain measured by IMD's rain gauges (0.25° grid, 24 h from 08:30 IST${prov ? ", provisional" : ""}); temperature, humidity, wind and sky from the Open-Meteo archive`,
    rainGauge: "Rain, 24 h to 08:30 (IMD)",
    near: "Risk nearby", nearNote: "Risk at listed MCG waterlogging points near this location.",
    noneNear: (km: number) => `No listed waterlogging points within ${km} km. An assessment is unavailable here.`,
    worst: (lv: string, name: string, d: string) => `Most serious nearby: ${lv} at ${name} (${d})`,
    others: "Other MCG spots nearby", posts: "Resident reports within 2 km (48 h)",
    noPosts: "No resident reports near here in the last 48 hours.", thisPoint: "About this spot", cause: "Cause (MCG)", ward: "Ward",
    zone: "Zone", approx: "Approximate place (village or sector centre), not the exact spot.", unverified: "Unverified resident report", verified: "✓ Resident report, verified by MCG",
    today: "Today",
  },
  hi: {
    info: "देखें कि इस जगह का जोखिम कैसे निकाला गया",
    close: "बंद करें", now: "अभी का मौसम", feels: "महसूस", humidity: "नमी", rain: "बारिश (पिछला घंटा)", wind: "हवा",
    next: "अगले 12 घंटे", days: "अगले 3 दिन", updated: "Open-Meteo से लाइव, लिया गया", wxFail: "मौसम लोड नहीं हुआ।",
    retry: "फिर कोशिश करें", loading: "लाइव मौसम लोड हो रहा है…",
    recorded: (d: string, prov: boolean) => `${d} का रीप्ले: IMD के रेन गेज में मापी गई बारिश (0.25° ग्रिड, सुबह 08:30 से 24 घंटे${prov ? ", अस्थायी" : ""}); तापमान, नमी, हवा और आसमान Open-Meteo आर्काइव से`,
    rainGauge: "बारिश, 08:30 तक 24 घंटे (IMD)",
    near: "आस-पास का जोखिम", nearNote: "यहाँ के पास MCG की सूची में शामिल जलभराव स्थलों का जोखिम।",
    noneNear: (km: number) => `${km} किमी के अंदर कोई सूचीबद्ध जलभराव स्थल नहीं है। यहाँ का आकलन उपलब्ध नहीं है।`,
    worst: (lv: string, name: string, d: string) => `आसपास सबसे गंभीर: ${name} पर ${lv} (${d})`,
    others: "आसपास की दूसरी MCG जगहें", posts: "2 किमी के अंदर लोगों की रिपोर्ट (48 घंटे)",
    noPosts: "पिछले 48 घंटों में यहाँ पास कोई रिपोर्ट नहीं।", thisPoint: "इस जगह के बारे में", cause: "कारण (MCG)", ward: "वार्ड",
    zone: "ज़ोन", approx: "अनुमानित जगह (गाँव या सेक्टर का केंद्र), सटीक जगह नहीं।", unverified: "बिना जाँची रिपोर्ट", verified: "✓ निवासी की रिपोर्ट, MCG द्वारा जाँची गई",
    today: "आज",
  },
};

const hhmm = (iso: string) => iso.slice(11, 16);
const fmtIst = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const dayName = (d: string, lang: Lang, today: string, sim: boolean) =>
  d === (sim ? SIM_DATE : new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })) ? today
    : new Date(`${d}T12:00:00+05:30`).toLocaleDateString(lang === "hi" ? "hi-IN" : "en-IN", { weekday: "short", day: "numeric", month: "short" });

export default function PlacePanel({ place, lang, mcg, posts, view, error, win, onWin, onClose, onPick }: {
  place: Place; lang: Lang; mcg: McgPoint[]; posts: Post[]; view: EngineView | null; error: string | null;
  win: WindowKey; onWin: (w: WindowKey) => void; onClose: () => void; onPick: (p: Place) => void;
}) {
  const s = T[lang];
  const [wx, setWx] = useState<Weather | null>(null);
  const [wxErr, setWxErr] = useState(false);
  const [wxTry, setWxTry] = useState(0);
  const sim = useSim();
  // The engine's row for each map point, in both windows (grey while it loads or if it can't be loaded).
  const rowsBy = useMemo(() => (view ? { next_24h: byMcgId(view.windows.next_24h.hotspots), day_2: byMcgId(view.windows.day_2.hotspots) } : null), [view]);
  const rowsFor = (id: string): Record<WindowKey, Row | undefined> | null =>
    rowsBy ? { next_24h: rowsBy.next_24h.get(id), day_2: rowsBy.day_2.get(id) } : null;
  const levelOf = (id: string) => rowsBy?.[win].get(id)?.level ?? "UNAVAILABLE";

  useEffect(() => {
    const ctrl = new AbortController();
    setWx(null); setWxErr(false);
    // Only this request may fill the panel: an older one (another place, or the simulator
    // switched since) that answers late is dropped.
    fetchWeather(place.lat, place.lon, ctrl.signal)
      .then((w) => { if (!ctrl.signal.aborted) setWx(w); })
      .catch(() => { if (!ctrl.signal.aborted) setWxErr(true); });
    return () => ctrl.abort();
  }, [place.lat, place.lon, sim, wxTry]);

  const thisMcg = place.kind === "mcg" ? mcg.find((p) => p.id === place.ref) : undefined;
  const thisPost = place.kind === "community" ? posts.find((p) => p.id === place.ref) : undefined;
  // MCG points near this place, closest first (not the point itself).
  const nearby = useMemo(() => mcg.map((p) => ({ p, d: metres(place.lat, place.lon, p.lat, p.lon) }))
    .filter((x) => !(thisMcg && x.p.id === thisMcg.id)).sort((a, b) => a.d - b.d), [mcg, place, thisMcg]);
  const within = nearby.filter((x) => x.d <= NEAR_M).slice(0, 5);
  const worst = within.reduce<(typeof within)[number] | null>((a, x) => (RANK[levelOf(x.p.id)] > (a ? RANK[levelOf(a.p.id)] : -2) ? x : a), null);
  const since = (sim ? simNow().getTime() : Date.now()) - 48 * 3600_000;
  const nearPosts = posts.filter((p) => new Date(p.created_at).getTime() >= since && metres(place.lat, place.lon, p.lat, p.lon) <= 2000);

  const pointList = (list: typeof nearby) => (
    <ul className="mt-1.5 space-y-1.5">
      {list.map(({ p, d }) => (
        <li key={p.id} className="flex items-start gap-2">
          <i className="mt-1 inline-block h-3 w-3 shrink-0 rounded-full border border-[#15232c]" style={{ background: COLOR[levelOf(p.id)] }} aria-hidden />
          <span className="min-w-0">
            <button type="button" className="text-left text-[13.5px] font-semibold text-accent hover:underline"
              onClick={() => onPick({ name: p.name, label: p.landmark || p.name, lat: p.lat, lon: p.lon, kind: "mcg", ref: p.id })}>{p.name}</button>
            <span className="block text-[12.5px] text-ink-2">{label(levelOf(p.id), lang)} · {fmtDistance(d)}</span>
          </span>
        </li>
      ))}
    </ul>
  );

  return (
    <aside aria-label={place.name} className="absolute inset-x-3 bottom-20 z-20 flex max-h-[52%] flex-col overflow-hidden rounded-card border border-rule bg-paper shadow-xl lg:left-auto lg:right-4 lg:top-4 lg:max-h-none lg:w-[360px] xl:w-[390px]">
      <header className="flex items-start gap-3 border-b border-rule px-4 py-3">
        {place.kind === "mcg" && place.ref && (
          <a href={pointHref("spot", place.ref, win, sim)} title={s.info} aria-label={s.info}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-inner border border-rule bg-paper-2 text-accent transition-colors hover:border-accent hover:bg-accent-soft">
            <svg aria-hidden viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8v.1" />
            </svg>
          </a>
        )}
        <div className="min-w-0">
          <h2 className="text-[18px] font-bold leading-tight text-accent">{place.name}</h2>
          <p className="mt-0.5 text-[12.5px] text-ink-2">{place.label !== place.name ? place.label : ""}</p>
          {thisMcg && (
            <p className="text-[12.5px] text-ink-2">
              {[thisMcg.ward && `${s.ward} ${thisMcg.ward}`, thisMcg.zone && `${s.zone} ${thisMcg.zone}`].filter(Boolean).join(" · ")}
            </p>
          )}
        </div>
        <button type="button" className="btn btn--sm ml-auto shrink-0" onClick={onClose}>{s.close}</button>
      </header>

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4 text-[14px]">
        {thisMcg && (
          <>
            <RiskCard rows={rowsFor(thisMcg.id)} view={view} error={error} win={win} onWin={onWin} lang={lang} sim={sim} />
            <section className="rounded-inner bg-paper-2 px-3 py-2.5">
              <h3 className="text-[12px] font-bold uppercase tracking-wide text-muted">{s.thisPoint}</h3>
              <dl className="mt-1 space-y-0.5 text-[13px]">
                {thisMcg.cause && <div><dt className="inline text-muted">{s.cause}: </dt><dd className="inline">{thisMcg.cause}</dd></div>}
                {thisMcg.landmark && thisMcg.landmark !== thisMcg.name && <div className="text-ink-2">{thisMcg.landmark}</div>}
                {thisMcg.gps_status === "approximate" && <div className="text-[12px] font-semibold text-saffron-ink">{s.approx}</div>}
              </dl>
            </section>
          </>
        )}

        {thisPost && (
          <section className="rounded-inner bg-paper-2 px-3 py-2.5">
            <h3 className="text-[12px] font-bold uppercase tracking-wide text-muted">{s.thisPoint}</h3>
            <div className="mt-1 space-y-1.5">
              <img src={photoSrc(thisPost.photo_url)} alt="" className="max-h-48 w-full rounded-inner object-cover" />
              <p className="text-[13.5px]">{thisPost.note}</p>
              <p className="text-[12px] text-muted">{thisPost.source === "mcg" ? <McgTag lang={lang} /> : thisPost.verified ? <b className="text-accent">{s.verified}</b> : s.unverified} · {thisPost.display_name} · {fmtIst(thisPost.created_at)}</p>
            </div>
          </section>
        )}

        {!thisMcg && (
          <section>
            <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.near}</h3>
            {within.length === 0 ? <p className="mt-1.5 text-[13px] text-ink-2">{s.noneNear(NEAR_M / 1000)}</p> : (
              <>
                {worst && (
                  <p className="mt-2 flex flex-wrap items-center gap-2 text-[13.5px]">
                    <Status level={levelOf(worst.p.id)} lang={lang} />
                    <span>{s.worst(label(levelOf(worst.p.id), lang), worst.p.name, fmtDistance(worst.d))}</span>
                  </p>
                )}
                {pointList(within)}
                <p className="mt-1 text-[11.5px] text-muted">{s.nearNote}</p>
              </>
            )}
          </section>
        )}

        <section>
          <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.now}</h3>
          {!wx && !wxErr && <p className="mt-2 text-muted">{s.loading}</p>}
          {wxErr && (
            <p className="mt-2 flex flex-wrap items-center gap-2 font-semibold text-risk-red">
              {s.wxFail}
              <button type="button" className="btn btn--sm" onClick={() => setWxTry((n) => n + 1)}>{s.retry}</button>
            </p>
          )}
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
                <div className={wx.gauge ? "col-span-2" : ""}><dt className="inline text-muted">{wx.gauge ? s.rainGauge : s.rain} </dt>
                  <dd className="inline font-semibold">{wx.gauge ? (wx.gauge.past24 ?? "–") : wx.now.precip} mm</dd></div>
                <div><dt className="inline text-muted">{s.wind} </dt><dd className="inline font-semibold">{Math.round(wx.now.wind)} km/h</dd></div>
              </dl>
              <h4 className="mt-4 text-[12.5px] font-bold text-ink-2">{s.next}</h4>
              <ol className="mt-1.5 grid grid-cols-6 gap-1 text-center text-[11.5px] tabular-nums">
                {wx.hours.map((h) => (
                  <li key={h.time} className="rounded-inner bg-paper-2 px-0.5 py-1">
                    <span className="block text-muted">{hhmm(h.time)}</span>
                    <span className="block text-[15px]" aria-hidden>{weatherIcon(h.code)}</span>
                    <span className="block font-semibold">{Math.round(h.temp)}°</span>
                    {h.prob !== null && <span className="block text-accent">{h.prob}%</span>}
                  </li>
                ))}
              </ol>
              <h4 className="mt-4 text-[12.5px] font-bold text-ink-2">{s.days}</h4>
              <ul className="mt-1 divide-y divide-rule text-[13px] tabular-nums">
                {wx.days.map((d) => (
                  <li key={d.date} className="flex items-center gap-2 py-1.5">
                    <span className="w-24 shrink-0">{dayName(d.date, lang, s.today, sim)}</span>
                    <span aria-hidden>{weatherIcon(d.code)}</span>
                    <span className="min-w-0 flex-1 truncate text-ink-2">{d.category ? d.category[lang] : weatherText(d.code, lang)}</span>
                    <span className="font-semibold">{Math.round(d.tmax)}° / {Math.round(d.tmin)}°</span>
                    <span className="w-20 text-right text-accent">{d.precip ?? "–"} mm{d.prob !== null ? ` · ${d.prob}%` : ""}</span>
                  </li>
                ))}
              </ul>
              <p className={`mt-2 text-[11px] ${wx.recorded ? "font-semibold text-saffron-ink" : "text-muted"}`}>
                {wx.recorded ? s.recorded(SIM_LABEL[lang], !!wx.gauge?.provisional) : `${s.updated} ${fmtIst(wx.fetchedAt)} IST`}
              </p>
            </>
          )}
        </section>

        {thisMcg && nearby.length > 0 && (
          <section>
            <h3 className="text-[13px] font-bold uppercase tracking-wide text-muted">{s.others}</h3>
            {pointList(nearby.slice(0, 3))}
          </section>
        )}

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
