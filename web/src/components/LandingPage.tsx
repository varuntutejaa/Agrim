// One screen that tells a first-time visitor (or a judge) what Agrim is and where to go.
// The hero carries the product itself: the MCG risk engine's outlook as a board (live, or in
// simulator mode a historical storm replay), over a decorative drawing of rain on the city.
// Below: live cards, the numbers, a tour of the app with real screenshots, and the ways in.
// Motion stops for "reduce motion" visitors.
import { useEffect, useState } from "react";
import { type EngineState, type Level, type Row, LEVELS, RANK, SHORT, STATUS, byMcgId, countPoints, fmtIst, label, rainText, windowName } from "../engine";
import { type McgPoint, fetchMcgPoints, fetchPosts } from "../live/api";
import { SIM_LABEL } from "../sim";
import type { View } from "../types";
import HeroScene from "./home/HeroScene";
import LiveNow from "./home/LiveNow";
import PlaceSearch from "./PlaceSearch";
import Tour, { type TourStep } from "./home/Tour";
import { CountUp, Reveal, useInView } from "./home/motion";

export type MapOpen = { point?: string };
type Props = {
  engine: EngineState;
  go: (v: View, tab?: "method" | "data" | "sources") => void;
  openMap: (o: MapOpen) => void;
};

const BOARD_ROWS = 4;
const MORE = "row-btn whitespace-nowrap border-b border-rule py-4 text-[15px] font-medium underline decoration-1 underline-offset-[0.2em] md:pr-4";

function Status({ level }: { level: Level }) {
  return <span className={`status ${STATUS[level]}`}>{label(level)}</span>;
}

/** The MCG points, once (the board, the numbers and the live card all count them). */
function useMcgPoints() {
  const [pts, setPts] = useState<McgPoint[] | null>(null);
  useEffect(() => { fetchMcgPoints().then((f) => setPts(f.points)).catch(() => {}); }, []);
  return pts;
}

/** The engine's outlook as a board: points per level (counting up), then the most serious spots (each opens on the map). */
function Board({ engine, points, openMap }: { engine: EngineState; points: McgPoint[] | null; openMap: Props["openMap"] }) {
  const [ref, seen] = useInView<HTMLElement>();
  const { view, error, sim } = engine;
  const ids = (points ?? []).map((p) => p.id);
  const c = view && points ? countPoints(ids, view.windows.next_24h.hotspots) : null;
  const c2 = view && points ? countPoints(ids, view.windows.day_2.hotspots) : null;
  // The most serious spots over both windows, with the window each is worst in.
  const worst = new Map<number, { r: Row; k: "next_24h" | "day_2" }>();
  for (const k of ["next_24h", "day_2"] as const) {
    for (const r of view?.windows[k].hotspots ?? []) {
      const had = worst.get(r.hotspot_id);
      if (RANK[r.level] >= RANK.YELLOW && (!had || RANK[r.level] > RANK[had.r.level])) worst.set(r.hotspot_id, { r, k });
    }
  }
  const rows = [...worst.values()].sort((a, b) => RANK[b.r.level] - RANK[a.r.level] || (b.r.details.risk ?? 0) - (a.r.details.risk ?? 0)).slice(0, BOARD_ROWS);
  const ok = view?.available;
  return (
    <figure ref={ref} className="plate relative z-10 m-0 w-full" aria-label="Flood risk board">
      <div className="flex items-baseline justify-between gap-4 border-b border-ink-rule px-5 py-4">
        <span className="flex items-center gap-2.5 text-[18px] font-display font-medium tracking-[-0.02em]">
          {sim ? <span className="inline-block h-2.5 w-2.5 rounded-full bg-accent-2" aria-hidden />
            : ok && <span className="live-dot inline-block h-2.5 w-2.5 rounded-full bg-dot-green" aria-hidden />}
          {sim ? `Historical storm replay · ${SIM_LABEL.en}` : view && !ok ? "Risk information unavailable" : "Today, next 24 h"}
        </span>
        <span className="text-[13px] text-paper-dim">Gurugram</span>
      </div>
      {c && c2 && view ? (
        <>
          {/* In the replay the header names the storm, so say which window the counts are for. */}
          {sim && <p className="border-b border-ink-rule px-5 py-1.5 text-[12.5px] font-medium text-ink-2">{windowName("next_24h", sim)}</p>}
          <dl className="m-0 grid grid-cols-5 border-b border-ink-rule">
            {LEVELS.map((l) => (
              <div key={l} className="border-l border-ink-rule px-3 py-3 first:border-l-0">
                <dt className="flex items-center gap-1.5 text-[12.5px] text-paper-dim">
                  <span className={`status ${STATUS[l]} !min-h-0 !border-0 !bg-transparent !p-0 !text-[12.5px] !font-medium`}>{SHORT[l].en}</span>
                </dt>
                <dd className="m-0 mt-1 text-[32px] font-display font-medium leading-none tracking-[-0.02em] text-ink">
                  <CountUp to={c[l]} run={seen} />
                </dd>
              </div>
            ))}
          </dl>
          <p className="border-b border-ink-rule px-5 py-2 text-[13px] text-ink-2">
            {windowName("day_2", sim)}: {LEVELS.filter((l) => l !== "GREEN" && l !== "UNAVAILABLE" && c2[l]).map((l) => `${c2[l]} ${SHORT[l].en}`).join(", ") || "no spot at Moderate or worse"}
            {" "}· MCG points, {points!.length} in all
          </p>
          {rows.length > 0 ? (
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="text-[13px] text-paper-dim">
                  <th scope="col" className="px-5 pb-2 pt-3 font-medium">Spot</th>
                  <th scope="col" className="pb-2 pt-3 font-medium">When</th>
                  <th scope="col" className="px-5 pb-2 pt-3 text-right font-medium">Risk</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ r, k }) => {
                  const open = () => openMap({ point: r.mcg_ids[0] });
                  return (
                    <tr key={r.hotspot_id} className="board-row border-t border-ink-rule" tabIndex={0} onClick={open}
                      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}
                      aria-label={`${r.name}: open on the map`}>
                      <td className="px-5 py-2.5 text-[15px] font-medium">{r.name}
                        {rainText(r.rain) && <span className="block text-[12.5px] font-normal text-paper-dim">{rainText(r.rain)}</span>}</td>
                      <td className="py-2.5 text-[13px] text-ink-2">{r.peak_at ? fmtIst(r.peak_at).replace(/,? \d{4}/, "") : windowName(k, sim)}</td>
                      <td className="px-5 py-2.5 text-right"><Status level={r.level} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : ok && (
            <p className="px-5 py-4 text-[14px] text-ink-2">No MCG spot at Moderate risk or worse in the next 48 hours.</p>
          )}
          <figcaption className={`border-t border-ink-rule px-5 py-3 text-[13px] ${sim || !ok ? "font-semibold text-accent-2" : "text-paper-dim"}`}>
            {sim ? `A replay of a past storm: the MCG risk engine run on the satellite rain recorded from ${SIM_LABEL.en}, not an advance forecast.`
              : !ok ? "No usable forecast right now, so every point is grey (information unavailable). That does not mean it is safe."
              : `MCG risk engine on forecast rain (ECMWF, GFS, ICON), issued ${fmtIst(view.issued_at!)} IST. Experimental: not yet validated against enough real flooding.`}
            {" "}Levels are relative severity, not chances of flooding.{rows.length ? " Click a spot to see it on the map." : ""}
          </figcaption>
        </>
      ) : (
        <p className="px-5 py-10 text-[14px] text-paper-dim">
          {error && !sim ? "The risk engine's results couldn't be loaded. No risk levels are shown, which does not mean it is safe."
            : "Loading the risk engine's results… (the free server can take up to a minute to wake)"}
        </p>
      )}
    </figure>
  );
}

/** The numbers behind the map, counting up as they scroll into view. */
function Numbers({ engine, points }: { engine: EngineState; points: McgPoint[] | null }) {
  const [ref, seen] = useInView<HTMLDListElement>();
  const [reports, setReports] = useState<number | null>(null);
  const { view, sim } = engine;
  useEffect(() => { fetchPosts(168).then((p) => setReports(p.length)).catch(() => {}); }, [sim]);
  const ids = (points ?? []).map((p) => p.id);
  const by = view ? byMcgId(view.windows.next_24h.hotspots) : null;
  const rated = by ? ids.filter((id) => by.get(id)?.details.V != null).length : 0;
  const items: [number, string, string][] = [
    [points?.length ?? 0, "MCG waterlogging points", "on the map, from MCG's monsoon list"],
    [view?.available ? rated : 0, "rated by the risk engine", "the rest are grey: location not verified, so no assessment"],
    sim ? [1, "rain source", "NASA's satellite rain, recorded (a replay, not a forecast)"] : [3, "weather models", "ECMWF, GFS and ICON, each run through the engine"],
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

export default function LandingPage({ engine, go, openMap }: Props) {
  const points = useMcgPoints();
  const steps: TourStep[] = [
    { key: "live", title: "The live map", img: "map.jpg", cta: "Open the map",
      text: "All of Gurugram district on satellite imagery: MCG's waterlogging points coloured by the MCG risk engine, residents' reports and your own live location. Click any spot for its risk and weather.",
      alt: "Agrim's map in the storm replay of 23 Aug 2026: MCG's waterlogging points coloured by the risk engine's level for the second day, over satellite imagery", open: () => openMap({}) },
    { key: "place", title: "Any place, live", img: "place.jpg", cta: "Search on the map",
      text: "Search a road or a sector: the risk at the nearest MCG waterlogging points, with the rain expected, when it peaks and what to do, plus the weather now and for three days.",
      alt: "A waterlogging spot's card on Agrim's map: High risk in the storm replay, with the rain, the time of highest risk, the reasons and what to do", open: () => openMap({}) },
    { key: "routes", title: "A safer way", img: "routes.jpg", cta: "Check a trip",
      text: "Real road routes between two places, the time each takes, the risk levels of the MCG spots on each, and the one Agrim recommends.",
      alt: "Routes on Agrim's map: the recommended one in green, with their times and the risky spots on each", open: () => openMap({}) },
    { key: "community", title: "Report what you see", img: "community.jpg", cta: "Report waterlogging",
      text: "Residents post a photo, the exact spot and what's happening. Everyone sees it in Community and on the map.",
      alt: "Agrim's Community page: the report form and the latest residents' reports", open: () => go("community") },
    { key: "sathi", title: "Ask Agrim Sathi", img: "sathi.jpg", cta: "Ask on the map",
      text: "Ask which roads to avoid, or about a place and a time (\"Subhash Chowk tomorrow evening\"), in English or Hindi. Answers come from the risk engine and Agrim's data only.",
      alt: "Agrim Sathi, the chat helper, open on the map with suggested questions", open: () => openMap({}) },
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
              Know where Gurugram's roads are at risk of flooding, before you go.
            </h1>
            <p className="lead mt-4 max-w-[50ch] text-ink-2">
              A 48-hour risk outlook for MCG's waterlogging points from one risk engine, live weather for any place,
              residents' reports and a safer way around, on one map.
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
          <Board engine={engine} points={points} openMap={openMap} />
        </section>
      </div>

      <div className="mx-auto w-full max-w-[1360px] px-4 md:px-10">
        <Reveal className="pt-10 md:pt-14">
          <LiveNow engine={engine} points={points} openMap={() => openMap({})} openCommunity={() => go("community")} />
        </Reveal>
        <Reveal className="pt-10 md:pt-12"><Numbers engine={engine} points={points} /></Reveal>

        <Reveal as="section" className="mt-16 md:mt-24">
          <h2 className="mb-2 text-accent">See how it works</h2>
          <p className="mb-8 max-w-[60ch] text-[16px] text-ink-2">Five screens of the app, pictured in the simulator's storm replay of {SIM_LABEL.en}. Pick one, or let it play.</p>
          <Tour steps={steps} />
        </Reveal>

        <section className="mt-16 grid grid-cols-[minmax(0,1fr)] gap-4 md:mt-24 md:grid-cols-2 xl:grid-cols-4" aria-label="Ways in">
          <Reveal delay={0}>
            <Way icon="map" title="Open the live map" onClick={() => openMap({})}
              text="Risk at MCG's waterlogging points, residents' reports and live weather for all of Gurugram. Search any place or check a trip." />
          </Reveal>
          <Reveal delay={100}>
            <Way icon="people" title="Report waterlogging" onClick={() => go("community")}
              text="Post a photo, the exact spot and what's happening. It appears in Community and on the map at once." />
          </Reveal>
          <Reveal delay={200}>
            <Way icon="chat" title="Ask Agrim Sathi" onClick={() => window.dispatchEvent(new Event("agrim:open-sathi"))}
              text="Which roads to avoid, or what is on your route, in English or हिन्दी. Answers from the risk engine and Agrim's data." />
          </Reveal>
          <Reveal delay={300}>
            <Way icon="desk" title="MCG staff" onClick={() => go("ops")}
              text="Sign in for the desk: orders per zone from the risk engine, the SOP checklist, citizen alerts and field reports." />
          </Reveal>
        </section>

        <nav aria-label="More about Agrim" className="mt-16 grid grid-cols-[minmax(0,1fr)] border-t border-rule md:mt-24 md:grid-cols-2 xl:grid-cols-4">
          <button type="button" className={MORE} onClick={() => go("community")}>Residents' reports</button>
          <button type="button" className={MORE} onClick={() => go("about", "method")}>How risk is worked out</button>
          <button type="button" className={MORE} onClick={() => go("about", "data")}>Data & assumptions</button>
          <button type="button" className={MORE} onClick={() => go("about", "sources")}>Sources & credits</button>
        </nav>

        <section aria-label="About the data" className="mt-12 border-t border-rule pt-8 md:mt-16">
          <p className="max-w-[72ch] text-[14px] leading-relaxed text-muted">
            Everything on Agrim is real data, each with its source and time. Flood risk comes from one place, the MCG risk engine:
            rain (live: ECMWF, GFS and ICON forecasts; simulator: NASA's recorded satellite rain) times each spot's vulnerability,
            for the 155 spots on MCG's monsoon list (131 can be rated; the rest are grey). Levels are relative severity, not chances
            of flooding, and the live outlook is experimental: it has not yet been validated against enough real flooding. Weather is
            live from Open-Meteo; routes and times come from OpenStreetMap roads (OSRM). Residents' reports are unverified. The
            pictures are screenshots of Agrim; the drawing at the top is decoration. Gurugram, a SustainX 2026 prototype.
          </p>
        </section>
      </div>
    </div>
  );
}
