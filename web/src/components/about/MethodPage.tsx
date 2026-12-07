// How risk is worked out: the MCG flood-risk engine (flood_ml_engine), the only source of risk on the site.
// The engine's settings come from engineMethod.json (scripts/engine_method_json.py, copied from
// flood_ml_engine/config; tests/test_consistency.py checks it is current). The past-storm figures come from
// engineMetrics.json (scripts/engine_metrics.py, recomputed from the engine's stored results).
import type { ReactNode } from "react";

import { STATUS, type Level } from "../../engine";
import E from "./engineMethod.json";
import M from "./engineMetrics.json";

const LEVEL_ORDER: Level[] = ["GREEN", "YELLOW", "ORANGE", "RED", "UNAVAILABLE"];
const BANDS = E.hazard_bands as [number, number, string][];
const TIERS = ["Q1", "Q2", "Q3", "Q4"] as const;
const [t1, t2, t3] = E.tier_thresholds;
const TIER_RANGE: Record<(typeof TIERS)[number], string> = {
  Q1: `V below ${t1}`, Q2: `${t1} to ${t2}`, Q3: `${t2} to ${t3}`, Q4: `${t3} and above`,
};
const MATRIX = E.matrix as Record<string, Record<string, Level>>;
const LEVELS = E.levels as Record<Level, { label: { en: string; hi: string }; advice: { en: string; hi: string } }>;
const ACTIONS = E.actions as Record<string, string>;
const W = E.hazard_weights;
const VW = E.vulnerability_weights as Record<string, number>;
const pct = (x: number) => `${Math.round(x * 100)}%`;
const years = `${E.train_years[0]}–${String(E.train_years[E.train_years.length - 1]).slice(2)}`;
const floor = E.vuln_floor;

const Chip = ({ level }: { level: Level }) => <span className={`status ${STATUS[level]}`}>{LEVELS[level].label.en}</span>;

const VULN: [string, string][] = [
  ["c_drainage_cause", "MCG's recorded cause at the spot: no storm-water drain, GMDA drain overflow, low-lying, blocked or silted drain, runoff from higher ground"],
  ["c_imperviousness", "Built-up land within 250 m (ESA WorldCover 2021): paved ground sends rain straight to the road"],
  ["c_low_position", "Low ground in the city (SRTM elevation): water from higher areas ends up here"],
  ["c_local_depression", "Lower than the land around it within 250 m (SRTM; its error is as large as the signal, so weighted down)"],
  ["c_flatness", "Flat ground, so water drains away slowly (SRTM slope; coarse, so weighted down)"],
];

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="border-t border-rule pt-4">
      <span className="label">Step {n}</span>
      <h3 className="mt-1 text-[18px] font-semibold text-ink">{title}</h3>
      <div className="mt-2 space-y-3 text-[15px] leading-relaxed text-ink-2">{children}</div>
    </li>
  );
}

export default function MethodPage() {
  return (
    <div className="mx-auto max-w-[1360px] px-4 pb-20 pt-10 md:px-10 md:pt-14">
      <h1 className="h-page">One risk engine rates every MCG waterlogging spot, in the live outlook and in the storm replay.</h1>
      <div className="mt-6 max-w-[75ch] space-y-4 text-[16px] leading-[1.7] text-ink-2">
        <p>
          Every colour, count and warning on Agrim comes from the MCG flood-risk engine: the map, the hotspot cards, the home
          page, route checks, Agrim Sathi's answers, the MCG desk and its alerts. It rates the spots on the Municipal
          Corporation of Gurugram's monsoon list. The engine holds 155 of them; 131 have checked coordinates and are rated.
          The other 24 can't be placed on the weather grid (22 with unchecked coordinates, 2 with none), so they are shown in
          grey as <b>Information unavailable</b>, never as low risk. On the map MCG's list is 157 points: 131 sit on a rated
          spot and 26 are grey.
        </p>
        <p>
          <b>The levels are relative severity, not chances of flooding.</b> Low risk means the rain expected is not enough to
          raise the risk at that spot; it does not mean the spot can't flood. The live outlook is experimental: it has not yet
          been checked against enough real flooding.
        </p>
      </div>

      <section className="mt-14" aria-labelledby="levels">
        <h2 id="levels" className="h-sub">The five levels</h2>
        <div className="mt-4 hidden border-b border-rule pb-2 md:grid md:grid-cols-[200px_minmax(0,1fr)_minmax(0,1fr)] md:gap-6" role="presentation">
          <span className="label">Level</span><span className="label">For people travelling</span><span className="label">For MCG (the engine's action)</span>
        </div>
        <ul className="m-0 list-none border-t border-rule p-0 md:border-t-0">
          {LEVEL_ORDER.map((l) => (
            <li key={l} className="grid gap-2 border-b border-rule py-3.5 text-[15px] md:grid-cols-[200px_minmax(0,1fr)_minmax(0,1fr)] md:gap-6">
              <span><Chip level={l} /><span className="ml-2 text-[13px] text-muted" lang="hi">{LEVELS[l].label.hi}</span></span>
              <span className="text-ink-2">{LEVELS[l].advice.en}</span>
              <span className="text-[14px] text-ink-2">{ACTIONS[l] ?? "No automated assessment: check the spot before deciding."}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-14" aria-labelledby="steps">
        <h2 id="steps" className="h-sub">How a spot gets its level</h2>
        <ol className="m-0 mt-4 grid list-none gap-8 p-0 md:grid-cols-2 md:gap-x-10">
          <Step n={1} title="Rain hazard, H (0 to 100): how threatening the rain is, hour by hour">
            <p className="font-mono text-[14px] text-ink">
              H = 100 × ({W.intensity} × intensity + {W.accumulation} × accumulation + {W.anomaly} × unusual rain) × ({E.wetness_floor} + {+(1 - E.wetness_floor).toFixed(1)} × wetness)
            </p>
            <ul className="m-0 list-disc space-y-1.5 pl-5">
              <li><b>Intensity</b>: rain in the last 3 hours. <b>Accumulation</b>: rain in the last 24 hours. Each counts from 0 to 1 between a light and a very heavy amount.</li>
              <li><b>Unusual rain</b>: an Isolation Forest, a machine-learning model trained on the monsoon hours of {years} (rain over the last hour to the last 7 days, the wettest hour, soil moisture), scores how unusual each hour is. Only the most unusual 10% of hours count, and only once rain has actually fallen.</li>
              <li><b>Wetness</b>: soil moisture. On dry ground the hazard is cut to {pct(E.wetness_floor)}; soaked ground keeps all of it.</li>
              <li>Bands: {BANDS.map(([lo, hi, b]) => `${b} ${lo}–${Math.min(hi, 100)}`).join(", ")}.</li>
            </ul>
          </Step>
          <Step n={2} title="Vulnerability, V (0 to 100): how prone the place is, whatever the weather">
            <p>A weighted score of five things about the spot. Each weight is how much it matters times how reliable the data is:</p>
            <ul className="m-0 list-none space-y-1.5 p-0">
              {VULN.map(([k, t]) => (
                <li key={k} className="grid grid-cols-[48px_minmax(0,1fr)] gap-2">
                  <span className="font-semibold tabular-nums text-ink">{pct(VW[k])}</span><span>{t}</span>
                </li>
              ))}
            </ul>
            <p>
              V ranks spots within MCG's list: a low V means less vulnerable than the other listed spots, not safe. Quarters
              (Q1 to Q4) are cut at V = {t1}, {t2} and {t3}, the quartiles of the 118 spots whose cause MCG recorded. For the
              13 rated spots with no recorded cause, V is provisional and the card shows the range it could take. K-Means
              clustering sorts the spots into three profiles (for example "low-lying old city, dense, with documented drainage
              problems"), shown on each card to explain the score.
            </p>
          </Step>
          <Step n={3} title="Warning level: the rain's band against the place's quarter">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[440px] border-collapse text-[14px]">
                <caption className="sr-only">Warning level by rain hazard band and vulnerability quarter</caption>
                <thead>
                  <tr className="border-b border-rule text-left">
                    <th scope="col" className="label py-2 pr-3 font-normal">Rain hazard band</th>
                    {TIERS.map((q) => (
                      <th key={q} scope="col" className="py-2 pr-2 font-normal">
                        <span className="label block">{q}</span><span className="text-[12px] text-muted">{TIER_RANGE[q]}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {BANDS.map(([lo, hi, b]) => (
                    <tr key={b} className="border-b border-rule">
                      <th scope="row" className="py-2 pr-3 text-left font-semibold capitalize text-ink">
                        {b} <span className="font-normal text-muted">({lo}–{Math.min(hi, 100)})</span>
                      </th>
                      {TIERS.map((q) => <td key={q} className="py-2 pr-2"><Chip level={MATRIX[b][q]} /></td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p>The engine rates every hour of the window; the card shows the highest level reached and the hour it peaks.</p>
          </Step>
          <Step n={4} title="Risk score, R: which spots come first within a level">
            <p className="font-mono text-[14px] text-ink">R = H × ({floor} + {+(1 - floor).toFixed(1)} × V / 100)</p>
            <p>
              The most vulnerable spot keeps all of the hazard, the least vulnerable {pct(floor)} of it. R orders spots on the
              home page and the MCG desk; it does not set the level. Like H and V it is an index, not a probability, and it
              is shown only under "Technical details" on each card.
            </p>
          </Step>
        </ol>
      </section>

      <section className="mt-14 grid grid-cols-[minmax(0,1fr)] gap-10 md:grid-cols-2" aria-labelledby="modes">
        <h2 id="modes" className="sr-only">Live outlook and storm replay</h2>
        <div className="rounded-card border border-rule p-5">
          <h3 className="text-[18px] font-semibold text-ink">Live outlook: next 24 h and 24–48 h</h3>
          <ul className="m-0 mt-3 list-disc space-y-1.5 pl-5 text-[15px] leading-relaxed text-ink-2">
            <li>Hourly rain forecasts from three weather models, ECMWF IFS, GFS and ICON (Open-Meteo), with ECMWF's soil moisture.</li>
            <li>The 7 days before now come from the same models' recent runs, so rain that has already fallen counts.</li>
            <li>The engine's ERA5 model, the one trained on hourly reanalysis rain, scores them. Each forecast is first mapped onto the rain the engine was trained on (fitted on archived forecasts for June to September {years}).</li>
            <li>Each model is scored on its own; the level shown is the one at least two of the three reach. The card lists each model's level. Models agreeing is not a measure of confidence.</li>
            <li>Scored again at most once an hour on the latest forecast. If no forecast can be loaded, or the latest is more than 14 hours old, every spot turns grey, never green.</li>
            <li><b>Experimental:</b> not yet validated against enough real flooding, and built for the June to September monsoon.</li>
          </ul>
        </div>
        <div className="rounded-card border border-rule p-5">
          <h3 className="text-[18px] font-semibold text-ink">Simulator: a historical storm replay</h3>
          <ul className="m-0 mt-3 list-disc space-y-1.5 pl-5 text-[15px] leading-relaxed text-ink-2">
            <li>Runs the engine's IMERG model on the rain NASA's GPM satellites recorded at the time, half-hourly, with ERA5-Land soil moisture.</li>
            <li>It is a replay with rain measured afterwards, <b>not a forecast anyone had at the time</b>. It shows what the warnings would have looked like.</li>
            <li>Agrim's replay matches the engine's own stored results exactly: 63,928 hotspot-windows from 2023 to 2026 checked, 0 differences (docs/ENGINE_REPLAY_CHECK.md).</li>
            <li>The same map, cards, colours and desk as the live outlook, so the two can be read the same way.</li>
          </ul>
        </div>
      </section>

      <section className="mt-16" aria-labelledby="engine-eval">
        <h2 id="engine-eval" className="h-sub">How the engine lined up with past storms</h2>
        <p className="mt-3 max-w-[75ch] text-[15px] leading-relaxed text-ink-2">
          <b>These are historical event-alignment figures, not prediction accuracy.</b> The engine was replayed on the satellite rain
          that was actually recorded, not on forecasts, and its warnings were compared with a small set of documented storms and
          news-matched waterlogging reports. Days with warnings but no report are not labelled, so there is no false-alarm rate.
        </p>
        <ul className="m-0 mt-5 grid list-none gap-0 border-t border-rule p-0 md:grid-cols-3 md:gap-6 md:border-t-0">
          {([
            [`${M.probable.imerg_pct}%`,
              <>of probable waterlogging cases ({M.probable.imerg} of {M.probable.n} hotspot-days) had an Orange or Red warning on the
                documented day, against <b>{M.probable.era5_pct}%</b> ({M.probable.era5} of {M.probable.n}) for the baseline, the engine's
                earlier ERA5 model.</>,
              <>"Probable, needs verification": news-matched, not checked on the ground. {M.probable.n} hotspot-days on {M.probable.dates} storm
                dates ({M.probable.largest_date_n} on {new Date(M.probable.largest_date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}).
                The engine's write-up gives 58.3% for the baseline; its stored results give {M.probable.era5} of {M.probable.n} at Orange or
                Red ({M.probable.era5_yellow_or_above} only if Yellow is counted), so {M.probable.era5_pct}% is shown.</>],
            [`${M.top10_2026.imerg} of ${M.top10_2026.n}`,
              <>held-out 2026 storm dates ranked in the top 10% of that monsoon's days by hazard (baseline: {M.top10_2026.era5} of {M.top10_2026.n}).</>,
              <>2026 was not used to set any threshold. Its satellite rain is still NASA's provisional early run.</>],
            [`${M.high_severe.imerg} of ${M.high_severe.n}`,
              <>documented storm dates (2023–2026) reached high or severe hazard (baseline: {M.high_severe.era5} of {M.high_severe.n}).</>,
              <>{M.high_severe.in_sample} of the {M.high_severe.n} dates are from 2023–25, the years the thresholds were fitted on.</>],
          ] as const).map(([big, what, basis]) => (
            <li key={big} className="border-b border-rule py-4 md:border-b-0 md:border-t md:pt-4">
              <span className="block text-[32px] font-bold leading-none tabular-nums text-accent">{big}</span>
              <p className="mt-2 text-[15px] text-ink">{what}</p>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">{basis}</p>
            </li>
          ))}
        </ul>
        <p className="mt-4 max-w-[75ch] text-[13px] leading-relaxed text-muted">
          Recomputed from the engine's stored results ({M.sources.join(", ")}); method in flood_ml_engine/docs/IMERG_PIPELINE_AND_RESULTS.md.
          Small samples and unverified labels: read these as a sign the engine responds to real storms, not as a hit rate.
          The live outlook has not been evaluated this way: it runs on forecasts, and these figures come from recorded rain.
        </p>
      </section>

      <section className="mt-16" aria-labelledby="limits">
        <h2 id="limits" className="h-sub">What it can't do yet</h2>
        <ul className="m-0 mt-4 max-w-[80ch] list-disc space-y-2 pl-5 text-[15px] leading-relaxed text-ink-2">
          <li>No ground truth yet: there is no record of which spots flooded on which days, so levels can't be called right or wrong. MCG's field reports after each storm (the desk's T+24 step) are how that record would start.</li>
          <li>Rain is read on a coarse grid of cells about 10 km across, so nearby spots get the same rain; the differences between them come from vulnerability.</li>
          <li>The live outlook uses forecasts, which miss or misplace heavy storms; the engine was trained on reanalysis and satellite rain, not forecasts.</li>
          <li>24 of MCG's spots can't be rated until their coordinates are checked, including Sheetla Mandir Road, the one spot with a verified flooding history.</li>
          <li>Drains, pumps and their condition on the day aren't in the engine: it doesn't know if a drain was cleared yesterday.</li>
          <li>Outside June to September the thresholds still apply, but they were set on monsoon months.</li>
        </ul>
        <p className="mt-4 max-w-[80ch] text-[13px] leading-relaxed text-muted">
          Full method: flood_ml_engine/docs/HAZARD_RISK_METHODOLOGY.md and STATIC_VULNERABILITY_METHODOLOGY.md. The engine's trained
          models and thresholds are used as they are; Agrim doesn't retrain or adjust them.
        </p>
      </section>
    </div>
  );
}
