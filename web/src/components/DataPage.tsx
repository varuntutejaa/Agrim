// "Data & assumptions": what Agrim runs on today, what it assumes, and what
// MCG data would add, with evidence that each item exists. The full version
// is docs/DATA_REQUIREMENTS.md; keep the two in step.
import type { ReactNode } from "react";
import M from "./about/engineMetrics.json";

const TRIB_WATCH = "https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/";
const TRIB_159 = "https://www.tribuneindia.com/news/gurugram/gurugram-flags-159-waterlogging-hotspots-ahead-of-monsoon-haryana-pushes-zero-flood-plan/";
const TRIB_154 = "https://www.tribuneindia.com/news/haryana/rain-unmasks-civic-lapses-gurugram-reports-waterlogging-at-154-locations";
const LOK_SABHA = "https://www.tribuneindia.com/news/haryana/natural-gradient-between-aravallis-najafgarh-drain-behind-ggram-flooding-centre-in-ls";
const REPUBLIC = "https://www.republicworld.com/amp/india/gurugram-rain-video-shows-submerged-roads-of-patel-nagar";
const ZONES8 = "https://www.tribuneindia.com/news/delhi/mcg-expands-cluster-zone-system-to-boost-civic-services-in-gurugram/";

const A = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className="link">{children}</a>
);

const PUBLIC_NOW: [string, string][] = [
  ["Live risk: hourly rain from 3 weather models for the next 48 h, and the 7 days before", "Open-Meteo (ECMWF IFS, GFS, ICON); soil moisture from ECMWF"],
  ["Storm replay: rain recorded by satellite every half hour, 2023 to 2026", "NASA GPM IMERG V07, with ERA5-Land soil moisture"],
  ["MCG's monsoon list: 155 waterlogging spots with ward, zone and recorded cause", "MCG public notice (contact names and numbers left out)"],
  ["Each spot's terrain and built-up land", "SRTM elevation, ESA WorldCover 2021"],
  ["Rain-gauge totals on the replay days (weather panels only)", "IMD gridded rainfall from rain gauges"],
  ["Past storms to compare with: news reports matched to MCG's spots", "The engine's flood-event file, every row linked to its source"],
];

type Ask = { id: string; data: string; evidence: ReactNode; unlocks: string; without: string };
const ASKS: Ask[] = [
  { id: "D1", data: "Checked locations for every listed spot, and the cause where none is recorded",
    evidence: <>159 hotspots graded 4 / 39 / 56 / 60 (<A href={TRIB_159}>Tribune, Apr 2026</A>); 155 under 24-hour watch, an officer for each (<A href={TRIB_WATCH}>Tribune, Jul 2026</A>)</>,
    unlocks: "All 155 spots rated, not 131; a firm vulnerability score for the 13 spots with no recorded cause",
    without: "22 spots with unchecked coordinates and 2 with none are shown grey, not rated" },
  { id: "D2", data: "Post-storm records: each watched point, waterlogged or clear, depth, hours",
    evidence: <>154 locations listed after one storm (<A href={TRIB_154}>Tribune, May 2025</A>); geotagged field reports to the control room (<A href={TRIB_WATCH}>Tribune, Jul 2026</A>)</>,
    unlocks: "The ground truth the engine has never had: how often a warning was right, a false-alarm rate, and thresholds checked on Gurugram's own floods",
    without: "Only news-matched reports, so no false-alarm rate" },
  { id: "D3", data: "Rain gauge readings, live and since 2018",
    evidence: <>District station totals published after storms, e.g. Wazirabad 85 mm (<A href={REPUBLIC}>Republic, Sep 2025</A>); IMD weather stations</>,
    unlocks: "Measured rain for the past 7 days instead of the weather models' own recent runs, and a check on the cloudbursts forecasts miss",
    without: "Forecast-model rain; IMD's daily gauge grid only in the replay's weather panels" },
  { id: "D4", data: "Storm-drain alignments, capacity, desilting dates",
    evidence: <>Master drains at Narsinghpur, Khandsa Chowk and others; 544 km desilted (<A href={LOK_SABHA}>Lok Sabha reply, Aug 2025</A>)</>,
    unlocks: "Drain capacity and condition in each spot's vulnerability",
    without: "MCG's recorded cause at each spot (silted or blocked drain, no drain)" },
  { id: "D5", data: "Pump and equipment register",
    evidence: <>141 heavy-duty pumps, 77 suction tankers (<A href={LOK_SABHA}>Lok Sabha reply</A>)</>,
    unlocks: "Orders name the exact pump; shortfalls flagged",
    without: "Orders say \"pre-position a pump here\"" },
  { id: "D6", data: "Zone boundaries and duty roster",
    evidence: <>8 zones in 2 clusters (<A href={ZONES8}>Tribune, Jun 2026</A>); named chain of officers per point (<A href={TRIB_WATCH}>Jul 2026</A>)</>,
    unlocks: "Orders per zone, sent to the responsible engineer",
    without: "Zones from MCG's list; officers copy orders" },
  { id: "D7", data: "Citizen waterlogging complaints (time, place, no names)",
    evidence: <>Staff told to respond to complaints via the control room (<A href={TRIB_WATCH}>Tribune, Jul 2026</A>)</>,
    unlocks: "Live confirmation, with exact times",
    without: "Residents' reports on the Community page; officers use the Field check form" },
];

const ASSUMPTIONS: string[] = [
  "Forecast-model rain shows when and roughly where it rains, but misplaces or under-reads short cloudbursts.",
  "The engine's thresholds, weights and warning matrix are used as built: set on 2023-25 monsoon data, not yet checked against a full record of real flooding.",
  "Each spot gets the rain of its weather cell (about 10 km across); within a cell, spots differ only by vulnerability.",
  "Vulnerability ranks MCG's spots against each other; a low score means less prone than the others, not safe.",
  "MCG's printed coordinates are used where they could be checked; spots that couldn't are shown grey, not rated.",
  "SOP timings: orders at T-24 h, inlets and pumps by T-12 h, pumps running at Severe spots by T-3 h, field reports by T+24 h.",
  "MCG has pumps and crews to act on Moderate, High and Severe orders.",
  "Officers report what happened after storms; that is where the missing ground truth would come from.",
  "The storm replay uses rain recorded afterwards: always labelled a replay, never a forecast.",
  "Zones follow MCG's 8-zone structure (2026).",
];

export default function DataPage() {
  const COLS = "md:grid-cols-[48px_minmax(0,1.1fr)_minmax(0,1.3fr)_minmax(0,1.1fr)]";
  return (
    <div className="mx-auto max-w-[1360px] px-4 pb-20 pt-10 md:px-10 md:pt-14">
      <h1 className="h-page">
        Agrim runs on public data today. Here is what MCG's own data would add, and evidence that it exists.
      </h1>
      <p className="mt-5 max-w-[65ch] text-[16px] leading-[1.7] text-ink-2">
        Nothing here depends on data that doesn't exist. MCG already collects everything we ask for below; it just isn't
        published. The one item that doesn't exist yet, a sensor network, is a proposal, and Agrim works without it.
      </p>

      <div className="mt-14 grid grid-cols-[minmax(0,1fr)] gap-14 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="min-w-0">
          <h2 className="h-sub">Data we'd ask MCG / GMDA for</h2>
          <div className={`mt-4 hidden border-b border-rule pb-2 md:grid md:gap-x-4 ${COLS}`} role="presentation">
            <span className="label">#</span><span className="label">Data</span><span className="label">Evidence it exists</span>
            <span className="label">What it adds</span>
          </div>
          <ol className="m-0 mt-4 list-none border-t border-rule p-0 md:mt-0 md:border-t-0">
            {ASKS.map((a) => (
              <li key={a.id} className={`grid gap-y-1.5 border-b border-rule py-4 text-[14px] leading-relaxed md:gap-x-4 ${COLS}`}>
                <span className="text-[15px] font-semibold">{a.id}</span>
                <span className="font-semibold text-ink">{a.data}</span>
                <span className="text-ink-2">{a.evidence}</span>
                <span className="text-ink-2">
                  {a.unlocks}
                  <span className="mt-1 block text-[13px] text-muted">Today: {a.without}</span>
                </span>
              </li>
            ))}
            <li className={`grid gap-y-1.5 border-b border-rule py-4 text-[14px] leading-relaxed md:gap-x-4 ${COLS}`}>
              <span className="text-[15px] font-semibold">P1</span>
              {/* Counts from data/synthetic/proposed_sensors.geojson (meta.counts); tests/test_consistency.py checks them. */}
              <span className="font-semibold text-ink">Proposed sensor network: 25 rain gauges, 43 drain-level sensors, 8 underpass monitors</span>
              <span className="text-muted">Doesn't exist yet: a proposal. Spec, upkeep and cost: <a className="link" href="#/about/sensors">Sensors & infrastructure</a></span>
              <span className="text-ink-2">Measured rain for the cloudburst days, and live proof that water is rising<span className="mt-1 block text-[13px] text-muted">Today: nothing depends on them</span></span>
            </li>
          </ol>
          <p className="mt-4 text-[13px] leading-relaxed text-muted">Import templates for each item are in data/templates.</p>
        </section>

        <aside className="space-y-12">
          <section>
            <h2 className="h-sub">Runs today on public data</h2>
            <ul className="m-0 mt-4 list-none border-y border-rule p-0">
              {PUBLIC_NOW.map(([what, src]) => (
                <li key={what} className="border-b border-rule py-3 text-[14px] last:border-b-0">
                  <div className="font-medium text-ink">{what}</div>
                  <div className="mt-0.5 text-[13px] text-muted">{src}</div>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[13px] leading-relaxed text-muted">
              Why not IMD for live risk: the engine needs hourly rain at every spot for the next 48 hours and the 7 days before,
              free and machine-readable. Open-Meteo serves that for ECMWF, GFS and ICON. IMD's gauge grid is daily, so Agrim
              shows it in the replay's weather panels.
            </p>
            <p className="mt-2 text-[13px] leading-relaxed text-muted">
              Each spot's card lists every weather model's level. Models agreeing is not a probability or a measure of confidence.
            </p>
          </section>
          <section>
            <h2 className="h-sub">Why post-storm records (D2) matter most</h2>
            <p className="mt-3 text-[14px] leading-relaxed text-ink-2">
              The engine has never been checked against a full record of which spots flooded and which stayed dry. The only
              check so far uses news reports: replayed on recorded rain, {M.probable.imerg} of {M.probable.n} probable waterlogging
              cases had a High or Severe warning on the day. A day with a warning and no report can't be counted either way, so
              there is no false-alarm rate. MCG's post-storm records would give both.
            </p>
            <p className="mt-2 text-[13px]"><a className="link" href="#/about/method">How risk is worked out</a></p>
          </section>
        </aside>
      </div>

      <section className="mt-16">
        <h2 className="h-sub">Assumptions</h2>
        <ol className="m-0 mt-4 grid list-none gap-x-12 gap-y-3 border-t border-rule p-0 pt-4 md:grid-cols-2">
          {ASSUMPTIONS.map((a, i) => (
            <li key={a} className="flex gap-4 text-[14px] leading-relaxed text-ink-2">
              <span className="w-8 shrink-0 font-semibold text-ink">A{i + 1}</span>
              {a}
            </li>
          ))}
        </ol>
        <p className="mt-8 max-w-[72ch] text-[13px] leading-relaxed text-muted">
          Full version, including the draft data request to MCG: docs/DATA_REQUIREMENTS.md.
        </p>
      </section>
    </div>
  );
}
