// One screen that tells a first-time visitor (or a judge) what Agrim is and where to go.
// The hero carries the product itself: today's live forecast set as a departure board.
import type { HotspotRisk, RiskLevel, RiskResult, View } from "../types";
import { LEVEL_BG, LEVEL_LABEL } from "../risk";
import { t } from "../i18n";

type Props = { risk: RiskResult | null; ageHours: number | null; stored: boolean; go: (v: View, tab?: "backtest" | "data" | "sources") => void };

const BOARD_ROWS = 6;
const MORE = "row-btn whitespace-nowrap border-b border-rule py-4 text-[15px] font-medium underline decoration-1 underline-offset-[0.2em] md:pr-4";

function Status({ level }: { level: RiskLevel }) {
  return <span className={`status status--${level}`}>{LEVEL_LABEL[level]}</span>;
}

/** Today's forecast as a board: the counts, then the hotspots most at risk. */
function Board({ risk, ageHours, stored }: { risk: RiskResult | null; ageHours: number | null; stored: boolean }) {
  const c = risk?.meta.counts.next_24h;
  const rows = (risk?.hotspots ?? []).filter((h): h is Extract<HotspotRisk, { scored: true }> => h.scored).slice(0, BOARD_ROWS);
  const updated = risk && new Date(risk.meta.generated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const old = ageHours !== null && ageHours > 12;
  const ago = ageHours !== null ? t("en").ago(ageHours) : "";
  return (
    <figure className="plate m-0 w-full" aria-label="Today's forecast board">
      <div className="flex items-baseline justify-between gap-4 border-b border-ink-rule px-5 py-4">
        <span className="text-[18px] font-display font-medium tracking-[-0.02em]">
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
                <dd className="m-0 mt-1 text-[40px] font-display font-medium leading-none tracking-[-0.02em] text-ink">{c[l]}</dd>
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
                return (
                  <tr key={h.id} className="border-t border-ink-rule">
                    <td className="px-5 py-2.5 text-[15px] font-medium">{h.name}</td>
                    <td className="figure whitespace-nowrap py-2.5 text-right text-[18px]">
                      {w.rain.rain_24h.toFixed(0)}{"\u00a0"}<span className="text-[13px] font-medium text-paper-dim">mm</span>
                    </td>
                    <td className="px-5 py-2.5 text-right"><Status level={w.level} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <figcaption className={`border-t border-ink-rule px-5 py-3 text-[13px] ${old || stored ? "font-semibold text-accent-2" : "text-paper-dim"}`}>
            {stored ? "Stored copy" : "Live forecast"}, updated {updated} IST{old || stored ? ` (${ago})` : ""}. The {rows.length} hotspots most at risk.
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

/** One plate on the route: where it goes and what is there. */
function Way({ title, text, onClick }: { title: string; text: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="row-btn flex flex-col gap-3 rounded-card border border-rule bg-paper-2 p-6 md:p-8">
      <span className="text-[24px] font-display font-medium leading-[1.05] tracking-[-0.02em]">{title}</span>
      <span className="text-[15px] leading-relaxed text-ink-2">{text}</span>
    </button>
  );
}

export default function LandingPage({ risk, ageHours, stored, go }: Props) {
  return (
    <div>
      {/* Hero banner: the promise on the left, today's board on the right. */}
      <div className="border-b border-rule bg-[linear-gradient(180deg,var(--color-accent-soft),var(--color-paper))]">
      <section className="mx-auto grid w-full max-w-[1360px] grid-cols-[minmax(0,1fr)] items-center gap-10 px-4 py-10 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-16 md:px-10 md:py-14">
        <div>
          <h1 className="max-w-[16ch] text-[clamp(2rem,2.6vw+0.75rem,3.25rem)] leading-[1.08] text-accent">
            Agrim tells Gurugram which hotspots will flood.
          </h1>
          <p className="lead mt-6 max-w-[40ch] text-ink-2">
            Waterlogging forecast for the next 24 to 48 hours, and what MCG crews should do first.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <button type="button" className="btn btn--primary btn--lg" onClick={() => go("forecast")}>See today's forecast</button>
            <button type="button" className="btn btn--lg" onClick={() => go("simulator")}>Run a storm</button>
          </div>
        </div>
        <Board risk={risk} ageHours={ageHours} stored={stored} />
      </section>
      </div>
      <div className="mx-auto w-full max-w-[1360px] px-4 md:px-10">

      {/* The three ways in, set as a route: plates joined by a 2px rule. */}
      <section className="grid grid-cols-[minmax(0,1fr)] gap-4 pt-8 md:grid-cols-3 md:pt-16" aria-label="Ways in">
        <Way title="See today's forecast" text="Red, Amber or Green for every mapped hotspot, the reasons, and roads to avoid. English and हिन्दी." onClick={() => go("forecast")} />
        <Way title="Run a storm" text="Design a storm, replay a past monsoon day, or block a drain and watch which hotspots back up." onClick={() => go("simulator")} />
        <Way title="MCG desk" text="Orders per zone, the T-24 to T+24 checklist, officer overrides, citizen alerts and the scorecard." onClick={() => go("ops")} />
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
          simulated is marked as an exercise. Gurugram, a SustainX 2026 prototype.
        </p>
      </section>
      </div>
    </div>
  );
}
