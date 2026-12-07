import { useEffect, useState } from "react";
import { type EngineState, COLOR, LEVELS, RANK, SHORT, STATUS, byMcgId, countPoints, fmtIst, label } from "../engine";
import type { Lang } from "../i18n";
import { type McgPoint, type Post, fetchMcgPoints, fetchPosts, photoSrc } from "../live/api";
import { setPlace } from "../live/store";
import type { View } from "../types";
import PlaceSearch from "./PlaceSearch";
import { McgTag } from "./ui";

export type MapOpen = { point?: string; trip?: boolean };
type Props = {
  engine: EngineState;
  lang: Lang;
  go: (v: View) => void;
  openMap: (o: MapOpen) => void;
};

const COPY = {
  en: {
    city: "Gurugram, Haryana",
    title: "Check waterlogging before you leave",
    intro: "See areas at risk, check your route, or report waterlogging in Gurugram.",
    search: "Search near you",
    map: "Open risk map",
    report: "Report waterlogging",
    outlook: "Waterlogging outlook",
    next: "Next 24 hours",
    replay: "Historical storm replay",
    spots: "Listed waterlogging points",
    more: "View the 48-hour outlook",
    loading: "Loading the outlook…",
    unavailable: "Forecast unavailable",
    noForecast: "You can still check the map for listed waterlogging points and recent reports.",
    noHigh: "No assessed points at moderate risk or higher.",
    watch: "Places to watch",
    issued: "Updated",
    trip: "Check a route",
    reports: "Recent resident reports",
    viewReports: "View community reports",
    unverified: "Unverified", verified: "✓ Verified by MCG",
    empty: "No resident reports in the last 48 hours.",
    reportsUnavailable: "Couldn't load recent reports.",
    reportsLoading: "Loading reports…",
    kinds: { waterlogging: "Waterlogging", drain_blocked: "Blocked drain", road_blocked: "Road blocked", other: "Resident report" },
    depths: { ankle: "Ankle deep", knee: "Knee deep", waist: "Waist deep", vehicles_stuck: "Vehicles stuck" },
    by: "Reported by",
    fullPhoto: "Open the full photo",
    onMap: "Show on map",
  },
  hi: {
    city: "गुरुग्राम, हरियाणा",
    title: "निकलने से पहले जलभराव की स्थिति देखें",
    intro: "गुरुग्राम में जोखिम वाली जगहें देखें, अपना रास्ता जाँचें या जलभराव की रिपोर्ट करें।",
    search: "अपने आस-पास खोजें",
    map: "जोखिम नक्शा खोलें",
    report: "जलभराव की रिपोर्ट करें",
    outlook: "जलभराव का अनुमान",
    next: "अगले 24 घंटे",
    replay: "पिछले तूफ़ान का रीप्ले",
    spots: "सूचीबद्ध जलभराव स्थल",
    more: "48 घंटे का अनुमान देखें",
    loading: "अनुमान लोड हो रहा है…",
    unavailable: "पूर्वानुमान उपलब्ध नहीं",
    noForecast: "नक्शे पर जलभराव की सूचीबद्ध जगहें और हाल की रिपोर्टें देख सकते हैं।",
    noHigh: "जाँची गई जगहों में मध्यम या अधिक जोखिम नहीं है।",
    watch: "इन जगहों पर ध्यान दें",
    issued: "अपडेट",
    trip: "रास्ता जाँचें",
    reports: "निवासियों की हाल की रिपोर्टें",
    viewReports: "सभी रिपोर्टें देखें",
    unverified: "बिना जाँची", verified: "✓ MCG द्वारा जाँची गई",
    empty: "पिछले 48 घंटों में निवासियों की कोई रिपोर्ट नहीं।",
    reportsUnavailable: "हाल की रिपोर्टें लोड नहीं हो सकीं।",
    reportsLoading: "रिपोर्ट लोड हो रही हैं…",
    kinds: { waterlogging: "जलभराव", drain_blocked: "नाला बंद", road_blocked: "सड़क बंद", other: "निवासी की रिपोर्ट" },
    depths: { ankle: "टखने तक", knee: "घुटने तक", waist: "कमर तक", vehicles_stuck: "गाड़ियाँ फँसीं" },
    by: "रिपोर्ट की",
    fullPhoto: "पूरी फ़ोटो खोलें",
    onMap: "नक्शे पर देखें",
  },
};

const ICONS = {
  pin: <><path d="M20 10c0 5-8 10-8 10S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></>,
  map: <path d="m9 4-6 3v13l6-3 6 3 6-3V4l-6 3-6-3Zm0 0v13m6-10v13" />,
  route: <><circle cx="6" cy="18" r="2" /><circle cx="18" cy="6" r="2" /><path d="M8 18h8a3 3 0 0 0 0-6H8a3 3 0 0 1 0-6h8" /></>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6" />,
};

const banner = `${import.meta.env.BASE_URL}img/agrim-gurugram-`;

function Icon({ name, className = "h-5 w-5" }: { name: keyof typeof ICONS; className?: string }) {
  return <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden>{ICONS[name]}</svg>;
}

function Outlook({ engine, lang, openMap }: Omit<Props, "go">) {
  const s = COPY[lang];
  const [points, setPoints] = useState<McgPoint[]>([]);
  const [pointsError, setPointsError] = useState(false);
  useEffect(() => {
    let active = true;
    fetchMcgPoints().then(({ points }) => { if (active) setPoints(points); })
      .catch(() => { if (active) setPointsError(true); });
    return () => { active = false; };
  }, []);

  const { view, error, sim } = engine;
  const window = view?.windows.next_24h;
  const counts = view?.available && window && points.length
    ? countPoints(points.map((point) => point.id), window.hotspots)
    : null;
  const rowsById = byMcgId(window?.hotspots ?? []);
  const watch = points.flatMap((point) => {
    const row = rowsById.get(point.id);
    return row && RANK[row.level] >= RANK.YELLOW ? [{ point, row }] : [];
  }).sort((a, b) => RANK[b.row.level] - RANK[a.row.level] || (b.row.details.risk ?? 0) - (a.row.details.risk ?? 0)).slice(0, 3);
  const unavailable = error || pointsError || view?.available === false;

  return (
    <section aria-labelledby="outlook-title" className="min-w-0 rounded-[18px] border border-rule bg-paper shadow-[var(--shadow-card)]">
      <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-3 border-b border-rule px-5 py-4 sm:px-7 sm:py-5">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-inner bg-accent-soft text-accent"><Icon name="map" /></span>
          <div>
            <h2 id="outlook-title" className="text-[19px] font-bold leading-tight sm:text-[22px]">{s.outlook}</h2>
            <p className="mt-0.5 text-sm text-muted">{sim ? s.replay : s.next}</p>
          </div>
        </div>
        <button type="button" onClick={() => openMap({})} className="inline-flex min-h-9 items-center gap-2 rounded-inner text-left text-sm font-bold text-accent hover:underline">
          {s.more}<Icon name="arrow" className="h-4 w-4 shrink-0" />
        </button>
      </div>
      <div className="px-5 py-4 sm:px-7 sm:py-5">
        {counts ? (
          <>
            <dl aria-label={s.spots} className="grid grid-cols-2 gap-2.5 sm:grid-cols-5 sm:gap-3">
              {LEVELS.map((level) => (
                <div key={level} className="rounded-inner border border-rule bg-paper-2 px-3 py-2.5 sm:px-4 sm:py-3">
                  <dt className="flex items-center gap-2 text-xs font-semibold text-ink-2">
                    <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: COLOR[level] }} aria-hidden />
                    {SHORT[level][lang]}
                  </dt>
                  <dd className="mt-1 text-2xl font-bold leading-tight tabular-nums">{counts[level]}</dd>
                </div>
              ))}
            </dl>
            {watch.length > 0 ? (
              <>
                <h3 className="mb-1 mt-4 text-sm font-bold">{s.watch}</h3>
                <ul className="divide-y divide-rule">
                  {watch.map(({ point, row }) => (
                    <li key={point.id}>
                      <button type="button" className="flex w-full items-center justify-between gap-3 py-2 text-left text-sm font-semibold hover:text-accent"
                        onClick={() => openMap({ point: point.id })}>
                        <span>{point.name}</span><span className={`status shrink-0 ${STATUS[row.level]}`}>{label(row.level, lang)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            ) : null}
            <div className="mt-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-muted">
              {watch.length === 0 && <p className="text-sm">{s.noHigh}</p>}
              {!sim && view?.issued_at && <p className="text-xs">{s.issued} {fmtIst(view.issued_at, lang)} IST</p>}
            </div>
          </>
        ) : (
          <div role="status" className="rounded-inner border border-rule bg-paper-2 px-4 py-5">
            <p className="text-sm font-semibold">{unavailable ? s.unavailable : s.loading}</p>
            {unavailable && <p className="mt-1 text-sm leading-relaxed text-muted">{s.noForecast}</p>}
          </div>
        )}
      </div>
    </section>
  );
}

function RecentReports({ lang, go, openMap }: Pick<Props, "lang" | "go" | "openMap">) {
  const s = COPY[lang];
  const [posts, setPosts] = useState<Post[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    fetchPosts(48).then((result) => { if (active) setPosts(result.slice(0, 3)); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);
  return (
    <section aria-labelledby="reports-title" className="mx-auto max-w-[1280px] px-5 pt-7 sm:px-8 md:pt-10">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <h2 id="reports-title" className="text-xl font-bold">{s.reports}</h2>
        <button type="button" className="inline-flex items-center gap-2 text-sm font-bold text-accent hover:underline"
          onClick={() => go("community")}>{s.viewReports}<Icon name="arrow" className="h-4 w-4" /></button>
      </div>
      {posts?.length ? (
        <ul className="mt-4 grid gap-3 md:grid-cols-3">
          {posts.map((post) => (
            <li key={post.id} className="flex min-w-0 flex-col overflow-hidden rounded-card border border-rule bg-paper shadow-sm">
              <a href={photoSrc(post.photo_url)} target="_blank" rel="noreferrer" className="block bg-paper-3" title={s.fullPhoto}>
                <img src={photoSrc(post.photo_url)} alt={`${s.kinds[post.kind]}${post.place_name ? `, ${post.place_name}` : ""}`}
                  loading="lazy" className="aspect-[4/3] w-full object-cover" />
              </a>
              <div className="flex flex-1 flex-col p-4">
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <b className="text-[15px]">{s.kinds[post.kind]}</b>
                  {post.depth && <span className="rounded-full bg-accent-soft px-2 py-0.5 text-[12px] font-semibold text-accent">{s.depths[post.depth]}</span>}
                  <span className="ml-auto flex flex-wrap justify-end gap-1">
                    {post.source === "mcg" && <McgTag lang={lang} />}
                    {post.verified
                      ? <span className="rounded-full bg-accent px-2 py-0.5 text-[12px] font-semibold text-accent-ink">{s.verified}</span>
                      : <span className="tag">{s.unverified}</span>}
                  </span>
                </p>
                {post.place_name && (
                  <h3 className="mt-2 flex items-start gap-1.5 text-[16px] font-bold">
                    <Icon name="pin" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />{post.place_name}
                  </h3>
                )}
                <p className="mt-2 whitespace-pre-line break-words text-sm text-ink-2">{post.note}</p>
                <p className="mt-3 text-xs text-muted">{fmtIst(post.created_at, lang)} · {s.by} {post.display_name}</p>
                <div className="mt-auto pt-3">
                  <button type="button" className="btn btn--sm" onClick={() => {
                    setPlace({ name: post.place_name || s.kinds[post.kind], label: post.place_name || "", lat: post.lat, lon: post.lon, kind: "community", ref: post.id });
                    openMap({});
                  }}>{s.onMap}</button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p role="status" className="mt-4 rounded-card border border-rule bg-paper-2 px-4 py-4 text-sm text-muted">
          {failed ? s.reportsUnavailable : posts ? s.empty : s.reportsLoading}
        </p>
      )}
    </section>
  );
}

export default function LandingPage({ engine, lang, go, openMap }: Props) {
  const s = COPY[lang];
  return (
    <>
      <section aria-labelledby="home-title" className="relative bg-[#15232c]">
        <picture>
          <source media="(max-width: 640px)" srcSet={`${banner}1024.webp`} />
          <img src={`${banner}2240.webp`} srcSet={`${banner}1024.webp 1024w, ${banner}2240.webp 2240w`}
            sizes="100vw" width="2240" height="960" alt="" fetchPriority="high"
            className="pointer-events-none absolute inset-0 h-full w-full object-cover object-[64%_60%] md:object-[center_58%]" />
        </picture>
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-[linear-gradient(90deg,rgba(21,35,44,.92),rgba(21,35,44,.6)_56%,rgba(21,35,44,.16)),linear-gradient(0deg,rgba(21,35,44,.70),transparent_48%)] md:bg-[linear-gradient(90deg,rgba(21,35,44,.93),rgba(21,35,44,.72)_36%,rgba(21,35,44,.16)_72%,transparent),linear-gradient(0deg,rgba(21,35,44,.62),transparent_44%)]" />
        <div className="relative z-20 mx-auto max-w-[1280px] px-5 pb-18 pt-12 sm:px-8 md:pb-26 md:pt-20">
          <div className="max-w-[610px]">
            <p className="mb-4 flex items-center gap-2 text-sm font-semibold text-[#f0b450]"><Icon name="pin" className="h-4 w-4 shrink-0" />{s.city}</p>
            <h1 id="home-title" className="text-[clamp(2.2rem,4.6vw,4.125rem)] leading-[1.05] tracking-[-0.045em] text-white [text-wrap:pretty]">{s.title}</h1>
            <p className="mt-4 max-w-[42ch] text-base leading-relaxed text-[#e6eef3] sm:text-lg">{s.intro}</p>
            <div className="relative z-20 mt-6">
              <PlaceSearch lang={lang} size="lg" label={s.search} onPicked={(place) => { setPlace(place); openMap({}); }}
                onMap={() => { setPlace(null); openMap({}); }} />
            </div>
            <div className="mt-4 flex flex-wrap gap-2.5">
              <button type="button" className="btn btn--primary min-h-11" onClick={() => openMap({})}>{s.map}<Icon name="arrow" className="h-4 w-4" /></button>
              <button type="button" className="btn min-h-11 bg-paper" onClick={() => openMap({ trip: true })}><Icon name="route" className="h-4 w-4" />{s.trip}</button>
              <button type="button" className="inline-flex min-h-11 items-center rounded-inner px-1.5 text-[14px] font-semibold text-white underline decoration-white/50 underline-offset-4 hover:decoration-white sm:px-2" onClick={() => go("community")}>{s.report}</button>
            </div>
          </div>
        </div>
      </section>
      <div className="relative z-10 mx-auto -mt-8 max-w-[1280px] px-5 sm:px-8 md:-mt-12">
        <Outlook engine={engine} lang={lang} openMap={openMap} />
      </div>
      <RecentReports key={String(engine.sim)} lang={lang} go={go} openMap={openMap} />
    </>
  );
}
