// One screen that tells a first-time visitor (or a judge) what Agrim is and where to go.
// The hero carries the product itself: today's live forecast as a board, over an
// animated drawing of rain on the city. Below: the numbers, a tour of the app with
// real screenshots, and the ways in. Motion stops for "reduce motion" visitors.
import type { HotspotRisk, RiskLevel, RiskResult, View } from "../types";
import { LEVEL_BG, LEVEL_LABEL } from "../risk";
import { t } from "../i18n";
import HeroScene from "./home/HeroScene";
import Tour, { type TourStep } from "./home/Tour";
import { CountUp, Reveal, useInView } from "./home/motion";

export type MapOpen = { hotspot?: string; sim?: boolean; drainage?: boolean; xFactor?: boolean };
type Props = {
  risk: RiskResult | null; ageHours: number | null; stored: boolean;
  go: (v: View, tab?: "backtest" | "data" | "sources") => void;
  openMap: (o: MapOpen) => void;
};

const BOARD_ROWS = 6;
const MORE = "row-btn whitespace-nowrap border-b border-rule py-4 text-[15px] font-medium underline decoration-1 underline-offset-[0.2em] md:pr-4";

function Status({ level }: { level: RiskLevel }) {
  return <span className={`status status--${level}`}>{LEVEL_LABEL[level]}</span>;
}

/** Today's forecast as a board: counts that count up, then the hotspots most at risk (each opens on the map). */
function Board({ risk, ageHours, stored, openMap }: { risk: RiskResult | null; ageHours: number | null; stored: boolean; openMap: Props["openMap"] }) {
  const [ref, seen] = useInView<HTMLElement>();
  const c = risk?.meta.counts.next_24h;
  const rows = (risk?.hotspots ?? []).filter((h): h is Extract<HotspotRisk, { scored: true }> => h.scored).slice(0, BOARD_ROWS);
  const updated = risk && new Date(risk.meta.generated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const old = ageHours !== null && ageHours > 12;
  const ago = ageHours !== null ? t("en").ago(ageHours) : "";
  const live = risk && !old && !stored;
  return (
    <figure ref={ref} className="plate relative z-10 m-0 w-full" aria-label="Today's forecast board">
      <div className="flex items-baseline justify-between gap-4 border-b border-ink-rule px-5 py-4">
        <span className="flex items-center gap-2.5 text-[18px] font-display font-medium tracking-[-0.02em]">
          {live && <span className="live-dot inline-block h-2.5 w-2.5 rounded-full bg-dot-green" aria-hidden />}
          {risk && (old || stored) ? `Forecast of ${updated}` : "Today, next 24 h"}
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
            {stored ? "Stored copy" : "Live forecast"}, updated {updated} IST{old || stored ? ` (${ago})` : ""}. The {rows.length} hotspots most at risk; click one to see it on the map.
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
  const mapped = risk ? risk.hotspots.filter((h) => h.scored).length : 19;
  const models = risk?.meta.forecast_models.length ?? 3;
  const items: [number, string, string][] = [
    [mapped, "hotspots on the map", "of 21 listed from public reports; MCG lists 159"],
    [models, "weather models", "ECMWF, GFS and ICON vote on every hotspot"],
    [9, "monsoons of rain history", "2018 to 2026, each hotspot judged against its own"],
    [48, "hours ahead", "next 24 h and day 2, refreshed twice a day"],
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
  storm: (
    <>
      <path d="M7 15a4 4 0 1 1 .9-7.9A5.5 5.5 0 0 1 18.5 9 3.5 3.5 0 0 1 18 15H7Z" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="m8 18-1 3m5-3-1 3m5-3-1 3" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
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
    { key: "hotspot", title: "Every hotspot, scored", img: "hotspot.jpg", cta: "Open the map",
      text: "Red, Amber or Green for the next 24 and 48 hours, with the reasons: the rain, how low the spot sits, how much land drains to it.",
      alt: "A hotspot's panel on Agrim's satellite map: its risk level, the reasons, and its X-factor", open: () => openMap({ hotspot: "H002" }) },
    { key: "drainage", title: "Where the water goes", img: "drainage.jpg", cta: "Show drainage",
      text: "Flow paths from the ground's shape and the mapped drains show which hotspots feed which, and which outfalls to clear first.",
      alt: "Agrim's drainage view: flow lines and hotspot-to-hotspot links over satellite imagery", open: () => openMap({ drainage: true }) },
    { key: "xfactor", title: "Ground that floods", img: "xfactor.jpg", cta: "Show the X-factor",
      text: "The X-factor rates every 100 m of the city by how prone its ground is, and suggests places to check that aren't on the list yet.",
      alt: "Agrim's X-factor heatmap: the city's most flood-prone quarter shaded from yellow to deep red", open: () => openMap({ xFactor: true }) },
    { key: "squads", title: "Squads where they're needed", img: "squads.jpg", cta: "Run a storm",
      text: "In a simulated storm, pump squads are routed by road to the hotspots most likely to flood, each from the nearest base.",
      alt: "Agrim's simulator: a once-a-decade storm, with four pump squads routed by road to the riskiest hotspots", open: () => openMap({ sim: true }) },
    { key: "desk", title: "Orders for MCG", img: "desk.jpg", cta: "Open the MCG desk",
      text: "Orders per zone, the T-24 to T+24 checklist, officer overrides and citizen alerts, with drills kept apart from live operations.",
      alt: "Agrim's MCG desk in a drill: hotspots to prepare, the checklist timeline, and the order sheet", open: () => go("ops") },
  ];
  return (
    <div>
      {/* Hero: the promise and today's board, over an animated drawing of rain on the city. */}
      <div className="relative overflow-hidden border-b border-rule bg-[linear-gradient(180deg,var(--color-accent-soft),var(--color-paper))]">
        <HeroScene className="pointer-events-none absolute inset-x-0 bottom-0 h-[140px] w-full md:h-[190px]" />
        <section className="relative mx-auto grid w-full max-w-[1360px] grid-cols-[minmax(0,1fr)] items-center gap-10 px-4 pb-32 pt-8 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-16 md:px-10 md:pb-32 md:pt-10">
          <div className="relative z-10">
            <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-rule bg-paper/80 px-3 py-1 text-[13px] font-semibold text-accent backdrop-blur">
              <span className="inline-block h-2 w-2 rounded-full bg-accent-2" aria-hidden /> Monsoon early warning for Gurugram
            </p>
            <h1 className="max-w-[16ch] text-[clamp(2rem,2.6vw+0.75rem,3.25rem)] leading-[1.08] text-accent">
              Agrim tells Gurugram which hotspots will flood.
            </h1>
            <p className="lead mt-6 max-w-[40ch] text-ink-2">
              Waterlogging forecast for the next 24 to 48 hours, what MCG crews should do first, and where to send the pumps.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button type="button" className="btn btn--primary btn--lg" onClick={() => openMap({})}>See today's forecast</button>
              <button type="button" className="btn btn--lg bg-paper" onClick={() => openMap({ sim: true })}>Run a storm</button>
            </div>
          </div>
          <Board risk={risk} ageHours={ageHours} stored={stored} openMap={openMap} />
        </section>
      </div>

      <div className="mx-auto w-full max-w-[1360px] px-4 md:px-10">
        <Reveal className="pt-10 md:pt-14"><Numbers risk={risk} /></Reveal>

        <Reveal as="section" className="mt-16 md:mt-24">
          <h2 className="mb-2 text-accent">See how it works</h2>
          <p className="mb-8 max-w-[60ch] text-[16px] text-ink-2">Five screens, from the forecast to the pumps. Pick one, or let it play.</p>
          <Tour steps={steps} />
        </Reveal>

        <section className="mt-16 grid grid-cols-[minmax(0,1fr)] gap-4 md:mt-24 md:grid-cols-3" aria-label="Ways in">
          <Reveal delay={0}>
            <Way icon="map" title="See today's forecast" onClick={() => openMap({})}
              text="Red, Amber or Green for every mapped hotspot, the reasons, and roads to avoid. English and हिन्दी." />
          </Reveal>
          <Reveal delay={120}>
            <Way icon="storm" title="Run a storm" onClick={() => openMap({ sim: true })}
              text="Design a storm or replay a past monsoon day, block a drain, and route pump squads to the riskiest spots." />
          </Reveal>
          <Reveal delay={240}>
            <Way icon="desk" title="MCG desk" onClick={() => go("ops")}
              text="Orders per zone, the T-24 to T+24 checklist, officer overrides, citizen alerts and the scorecard." />
          </Reveal>
        </section>

        <nav aria-label="More about Agrim" className="mt-16 grid grid-cols-[minmax(0,1fr)] border-t border-rule md:mt-24 md:grid-cols-2 xl:grid-cols-4">
          <button type="button" className={MORE} onClick={() => go("drainage")}>Critical drain points</button>
          <button type="button" className={MORE} onClick={() => go("about", "backtest")}>Backtest on past floods</button>
          <button type="button" className={MORE} onClick={() => go("about", "data")}>Data & assumptions</button>
          <button type="button" className={MORE} onClick={() => go("about", "sources")}>Sources & credits</button>
        </nav>

        <section aria-label="About the data" className="mt-12 border-t border-rule pt-8 md:mt-16">
          <p className="max-w-[72ch] text-[14px] leading-relaxed text-muted">
            21 listed, 19 on the map, out of MCG's 159 hotspots, from public reports; the full list needs MCG data. Rain comes from three
            global weather models, judged against each hotspot's own 2018 to 2026 record, plus terrain and drains. Everything
            simulated is marked as an exercise, and the squad bases in the simulator are illustrative. The pictures are screenshots
            of Agrim; the drawing at the top is illustrative. Gurugram, a SustainX 2026 prototype.
          </p>
        </section>
      </div>
    </div>
  );
}
