// One screen that tells a first-time visitor (or a judge) what Agrim is and where to go.
// The hero carries the product itself: today's live forecast as a board, over a decorative
// drawing of rain on the city. Below: the numbers (all live), a tour of the app with real
// screenshots, and the ways in. Nothing simulated. Motion stops for "reduce motion" visitors.
import { useEffect, useState } from "react";
import { fetchMcgPoints, fetchPosts } from "../live/api";
import { SIM_LABEL, useSim } from "../sim";
import type { HotspotRisk, RiskLevel, RiskResult, View } from "../types";
import { LEVEL_BG, LEVEL_LABEL } from "../risk";
import { t } from "../i18n";
import HeroScene from "./home/HeroScene";
import LiveNow from "./home/LiveNow";
import PlaceSearch from "./PlaceSearch";
import Tour, { type TourStep } from "./home/Tour";
import { CountUp, Reveal, useInView } from "./home/motion";

export type MapOpen = { hotspot?: string };
type Props = {
  risk: RiskResult | null; ageHours: number | null; stored: boolean;
  go: (v: View, tab?: "backtest" | "data" | "sources") => void;
  openMap: (o: MapOpen) => void;
};

const BOARD_ROWS = 4;
const MORE = "row-btn whitespace-nowrap border-b border-rule py-4 text-[15px] font-medium underline decoration-1 underline-offset-[0.2em] md:pr-4";

function Status({ level }: { level: RiskLevel }) {
  return <span className={`status status--${level}`}>{LEVEL_LABEL[level]}</span>;
}

/** Today's forecast as a board: counts that count up, then the hotspots most at risk (each opens on the map). */
function Board({ risk, ageHours, stored, openMap }: { risk: RiskResult | null; ageHours: number | null; stored: boolean; openMap: Props["openMap"] }) {
  const [ref, seen] = useInView<HTMLElement>();
  const sim = useSim();
  const c = risk?.meta.counts.next_24h;
  const rows = (risk?.hotspots ?? []).filter((h): h is Extract<HotspotRisk, { scored: true }> => h.scored).slice(0, BOARD_ROWS);
  const updated = risk && new Date(risk.meta.generated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const old = !sim && ageHours !== null && ageHours > 12;
  const ago = ageHours !== null ? t("en").ago(ageHours) : "";
  const live = risk && !old && !stored;
  return (
    <figure ref={ref} className="plate relative z-10 m-0 w-full" aria-label="Today's forecast board">
      <div className="flex items-baseline justify-between gap-4 border-b border-ink-rule px-5 py-4">
        <span className="flex items-center gap-2.5 text-[18px] font-display font-medium tracking-[-0.02em]">
          {sim ? <span className="inline-block h-2.5 w-2.5 rounded-full bg-accent-2" aria-hidden />
            : live && <span className="live-dot inline-block h-2.5 w-2.5 rounded-full bg-dot-green" aria-hidden />}
          {sim ? `Replay · ${SIM_LABEL.en}` : risk && (old || stored) ? `Forecast of ${updated}` : "Today, next 24 h"}
        </span>
        <span className="text-[13px] text-paper-dim">Gurugram</span>
      </div>
      {c ? (
        <>
          <dl className="m-0 grid grid-cols-3 border-b border-ink-rule">
            {(["red", "amber", "green"] as const).map((l) => (
              <div key={l} className="border-l border-ink-rule px-5 py-3 first:border-l-0">
                <dt className="flex items-center gap-2 text-[13px] text-paper-dim">
                  <span className={`inline-block h-2 w-2 rounded-full ${LEVEL_BG[l]}`} aria-hidden />
                  {l === "red" ? "high" : l === "amber" ? "medium" : "low"}
                </dt>
                <dd className="m-0 mt-1 text-[40px] font-display font-medium leading-none tracking-[-0.02em] text-ink">
                  <CountUp to={c[l]} run={seen} />
                </dd>
              </div>
            ))}
          </dl>
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="text-[13px] text-paper-dim">
                <th scope="col" className="px-5 pb-2 pt-3 font-medium">Hotspot</th>
                <th scope="col" className="pb-2 pt-3 text-right font-medium">Rain</th>
                <th scope="col" className="px-5 pb-2 pt-3 text-right font-medium">Risk</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((h) => {
                const w = h.windows.next_24h;
                const open = () => openMap({ hotspot: h.id });
                return (
                  <tr key={h.id} className="board-row border-t border-ink-rule" tabIndex={0} onClick={open}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}
                    aria-label={`${h.name}: open on the map`}>
                    <td className="px-5 py-2.5 text-[15px] font-medium">{h.name}</td>
                    <td className="figure whitespace-nowrap py-2.5 text-right text-[18px]">
                      {w.rain.rain_24h.toFixed(0)}{" "}<span className="text-[13px] font-medium text-paper-dim">mm</span>
                    </td>
                    <td className="px-5 py-2.5 text-right"><Status level={w.level} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <figcaption className={`border-t border-ink-rule px-5 py-3 text-[13px] ${old || stored ? "font-semibold text-accent-2" : "text-paper-dim"}`}>
            {sim ? `Simulator replay: Agrim's rules on the rain IMD's gauges recorded from ${SIM_LABEL.en}. That rain was measured afterwards, so this is not a forecast available then, nor today's.`
              : `${stored ? "Stored copy" : "Live forecast"}, updated ${updated} IST${old || stored ? ` (${ago})` : ""}.`} The {rows.length} hotspots most at risk; click one to see it on the map.
          </figcaption>
        </>
      ) : (
        <p className="px-5 py-10 text-[14px] text-paper-dim">
          Loading today's forecast… (the free server can take up to a minute to wake)
        </p>
      )}
    </figure>
  );
}

/** The numbers behind the forecast, counting up as they scroll into view. */
function Numbers({ risk }: { risk: RiskResult | null }) {
  const [ref, seen] = useInView<HTMLDListElement>();
  const [mcg, setMcg] = useState<number | null>(null);
  const [reports, setReports] = useState<number | null>(null);
  const sim = useSim();
  useEffect(() => { fetchMcgPoints().then((f) => setMcg(f.points.length)).catch(() => {}); }, []);
  useEffect(() => { fetchPosts(168).then((p) => setReports(p.length)).catch(() => {}); }, [sim]);
  const mapped = risk ? risk.hotspots.filter((h) => h.scored).length : 0;
  const models = risk?.meta.forecast_models.length ?? 0;
  const items: [number, string, string][] = [
    [mapped, "hotspots forecast", "Red, Amber or Green for the next 48 hours"],
    [mcg ?? 0, "MCG waterlogging points", "on the map, from MCG's monsoon list"],
    sim ? [1, "rain source", "IMD's rain gauges, recorded (a replay, not a forecast)"] : [models, "weather models", "ECMWF, GFS and ICON vote on every hotspot"],
    [reports ?? 0, "residents' reports", "posted in the last 7 days (unverified)"],
  ];
  return (
    <dl ref={ref} className="m-0 grid grid-cols-2 gap-px overflow-hidden rounded-card border border-rule bg-rule md:grid-cols-4">
      {items.map(([n, label, note]) => (
        <div key={label} className="bg-paper px-5 py-5">
          <dd className="m-0 text-[44px] font-display font-bold leading-none tracking-[-0.03em] text-accent"><CountUp to={n} run={seen} /></dd>
          <dt className="mt-2 text-[15px] font-semibold text-ink">{label}</dt>
          <p className="mt-1 text-[13px] leading-snug text-muted">{note}</p>
        </div>
      ))}
    </dl>
  );
}

const ICONS = {
  map: (
    <path d="M9 3 3 6v15l6-3 6 3 6-3V3l-6 3-6-3Zm0 0v15m6-12v15" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
  ),
  people: (
    <>
      <circle cx="9" cy="8" r="3" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <circle cx="17" cy="9.5" r="2.4" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5M14.5 15.2c.8-.5 1.6-.7 2.5-.7 2.2 0 3.8 1.5 4.3 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </>
  ),
  chat: (
    <>
      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4H6.5A2.5 2.5 0 0 1 4 13.5v-8Z" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M8.5 9.5c1.2-1.6 2.4-1.6 3.5 0s2.3 1.6 3.5 0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </>
  ),
  desk: (
    <>
      <rect x="5" y="4" width="14" height="17" rx="2" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <path d="M9 4V3h6v1M8.5 10h7M8.5 14h7M8.5 18h4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </>
  ),
};

/** One way in: an icon, what it is, and an arrow that moves on hover. */
function Way({ icon, title, text, onClick }: { icon: keyof typeof ICONS; title: string; text: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="row-btn lift flex h-full flex-col gap-3 rounded-card border border-rule bg-paper p-6 text-left md:p-8">
      <span className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-accent-soft text-accent">
        <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden>{ICONS[icon]}</svg>
      </span>
      <span className="text-[22px] font-display font-semibold leading-[1.1] tracking-[-0.02em] text-ink">{title}</span>
      <span className="text-[15px] leading-relaxed text-ink-2">{text}</span>
      <span className="lift-arrow mt-auto text-[15px] font-semibold text-accent">Open →</span>
    </button>
  );
}

export default function LandingPage({ risk, ageHours, stored, go, openMap }: Props) {
  const steps: TourStep[] = [
    { key: "live", title: "The live map", img: "map.jpg", cta: "Open the map",
      text: "All of Gurugram district on satellite imagery: Agrim's forecast hotspots, MCG's waterlogging points, residents' reports and your own live location. Click any spot for its weather.",
      alt: "Agrim's live map: forecast hotspots, MCG's waterlogging points and residents' reports over satellite imagery", open: () => openMap({}) },
    { key: "place", title: "Any place, live", img: "place.jpg", cta: "Search on the map",
      text: "Search a road or a sector: the weather now and for three days, Agrim's forecast nearby and the nearest waterlogging points.",
      alt: "A searched place on Agrim's map, with live weather, Agrim's forecast nearby and the nearest waterlogging points", open: () => openMap({}) },
    { key: "routes", title: "A safer way", img: "routes.jpg", cta: "Check a trip",
      text: "Real road routes between two places, the time each takes, the flagged places on each, and the one Agrim recommends.",
      alt: "Routes on Agrim's map: the recommended one in green, with their times and flagged places", open: () => openMap({}) },
    { key: "community", title: "Report what you see", img: "community.jpg", cta: "Report waterlogging",
      text: "Residents post a photo, the exact spot and what's happening. Everyone sees it in Community and on the map.",
      alt: "Agrim's Community page: the report form and the latest residents' reports", open: () => go("community") },
    { key: "sathi", title: "Ask Agrim Sathi", img: "sathi.jpg", cta: "Ask on the map",
      text: "Ask which roads to avoid or what is on your route, in English or Hindi. Answers come from Agrim's live data only.",
      alt: "Agrim Sathi, the chat helper, answering a question about a trip", open: () => openMap({}) },
  ];
  return (
    <div>
      {/* Hero: what Agrim is, a place search, and today's live board, over a decorative drawing of rain. */}
      <div className="relative overflow-hidden border-b border-rule bg-[linear-gradient(180deg,#eaf3ff_0%,#dbe9fb_50%,#f6e3cc_100%)]">
        <HeroScene className="pointer-events-none absolute inset-x-0 bottom-0 h-[170px] w-full md:h-[310px]" />
        <section className="relative mx-auto grid w-full max-w-[1360px] grid-cols-[minmax(0,1fr)] items-center gap-10 px-4 pb-44 pt-8 md:grid-cols-[minmax(0,6fr)_minmax(0,6fr)] md:gap-14 md:px-10 md:pb-[215px] md:pt-8">
          <div className="relative z-10">
            <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-rule bg-paper/80 px-3 py-1 text-[13px] font-semibold text-accent backdrop-blur">
              <span className="live-dot inline-block h-2 w-2 rounded-full bg-dot-green" aria-hidden /> Live waterlogging map for all of Gurugram
            </p>
            <h1 className="max-w-[24ch] text-[clamp(2rem,2.4vw+0.75rem,3.1rem)] leading-[1.08] text-accent">
              Know where Gurugram's roads will flood, before you go.
            </h1>
            <p className="lead mt-4 max-w-[50ch] text-ink-2">
              A 48-hour waterlogging forecast, live weather for any place, residents' reports, MCG's waterlogging points
              and a safer way around, on one map.
            </p>
            <div className="mt-5">
              <PlaceSearch lang="en" size="lg" onPicked={() => openMap({})} />
              <p className="relative mt-2 inline-block rounded-full bg-paper/90 px-3 py-0.5 text-[12.5px] text-ink-2 shadow-sm">Any road, sector, village or landmark in Gurugram district</p>
            </div>
            <div className="mt-5 flex flex-wrap gap-3">
              <button type="button" className="btn btn--primary btn--lg" onClick={() => openMap({})}>Open the live map</button>
              <button type="button" className="btn btn--lg bg-paper" onClick={() => go("community")}>Report waterlogging</button>
              <button type="button" className="btn btn--lg bg-paper" onClick={() => window.dispatchEvent(new Event("agrim:open-sathi"))}>Ask Agrim Sathi</button>
            </div>
          </div>
          <Board risk={risk} ageHours={ageHours} stored={stored} openMap={openMap} />
        </section>
      </div>

      <div className="mx-auto w-full max-w-[1360px] px-4 md:px-10">
        <Reveal className="pt-10 md:pt-14">
          <LiveNow risk={risk} ageHours={ageHours} openMap={() => openMap({})} openCommunity={() => go("community")} />
        </Reveal>
        <Reveal className="pt-10 md:pt-12"><Numbers risk={risk} /></Reveal>

        <Reveal as="section" className="mt-16 md:mt-24">
          <h2 className="mb-2 text-accent">See how it works</h2>
          <p className="mb-8 max-w-[60ch] text-[16px] text-ink-2">Five screens of the live app. Pick one, or let it play.</p>
          <Tour steps={steps} />
        </Reveal>

        <section className="mt-16 grid grid-cols-[minmax(0,1fr)] gap-4 md:mt-24 md:grid-cols-2 xl:grid-cols-4" aria-label="Ways in">
          <Reveal delay={0}>
            <Way icon="map" title="Open the live map" onClick={() => openMap({})}
              text="Forecast, MCG's waterlogging points and residents' reports for all of Gurugram. Search any place or check a trip." />
          </Reveal>
          <Reveal delay={100}>
            <Way icon="people" title="Report waterlogging" onClick={() => go("community")}
              text="Post a photo, the exact spot and what's happening. It appears in Community and on the map at once." />
          </Reveal>
          <Reveal delay={200}>
            <Way icon="chat" title="Ask Agrim Sathi" onClick={() => window.dispatchEvent(new Event("agrim:open-sathi"))}
              text="Which roads to avoid, or what is on your route, in English or हिन्दी. Answers from Agrim's live data." />
          </Reveal>
          <Reveal delay={300}>
            <Way icon="desk" title="MCG staff" onClick={() => go("ops")}
              text="Sign in for the desk: orders per zone, the SOP checklist, overrides, alerts and field reports." />
          </Reveal>
        </section>

        <nav aria-label="More about Agrim" className="mt-16 grid grid-cols-[minmax(0,1fr)] border-t border-rule md:mt-24 md:grid-cols-2 xl:grid-cols-4">
          <button type="button" className={MORE} onClick={() => go("community")}>Residents' reports</button>
          <button type="button" className={MORE} onClick={() => go("about", "backtest")}>Backtest on past floods</button>
          <button type="button" className={MORE} onClick={() => go("about", "data")}>Data & assumptions</button>
          <button type="button" className={MORE} onClick={() => go("about", "sources")}>Sources & credits</button>
        </nav>

        <section aria-label="About the data" className="mt-12 border-t border-rule pt-8 md:mt-16">
          <p className="max-w-[72ch] text-[14px] leading-relaxed text-muted">
            Everything on Agrim is real data, each with its source and time. The forecast scores Agrim's hotspots from three global
            weather models plus terrain and drains; MCG's waterlogging points come from MCG's monsoon list (GPS as printed, a few
            typos fixed with evidence); weather is live from Open-Meteo; routes and times come from OpenStreetMap roads (OSRM).
            Residents' reports are unverified. The simulator is switched off. The pictures are screenshots of Agrim; the drawing at
            the top is decoration. Gurugram, a SustainX 2026 prototype.
          </p>
        </section>
      </div>
    </div>
  );
}
