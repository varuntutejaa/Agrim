// Every data source and credit in one place (full detail: docs/SOURCES.md).
import type { ReactNode } from "react";

import { COSTS } from "../../costs";
import M from "./engineMetrics.json";

const A = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className="link">{children}</a>
);

const DATA: [string, ReactNode, string][] = [
  ["Rain forecast", <><A href="https://open-meteo.com/">Open-Meteo</A>: ECMWF IFS, NOAA GFS, DWD ICON</>, "CC BY 4.0"],
  ["Rain record 2018 to 2026", <><A href="https://open-meteo.com/en/docs/historical-weather-api">Open-Meteo archive</A>: ECMWF IFS analysis, ECMWF ERA5</>, "CC BY 4.0; ERA5 © Copernicus Climate Change Service"],
  ["Elevation", <><A href="https://registry.opendata.aws/copernicus-dem/">Copernicus DEM GLO-30</A></>, "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA"],
  ["Built-up land", <><A href="https://esa-worldcover.org/">ESA WorldCover 2021</A></>, "© ESA WorldCover project / Copernicus Sentinel data, CC BY 4.0"],
  ["Drains and culverts, water bodies, roads, underpasses, flyovers, service lanes, place search",
    <><A href="https://www.openstreetmap.org/copyright">OpenStreetMap</A> via Nominatim and Overpass (fetched 4 Dec 2026)</>, "© OpenStreetMap contributors, ODbL"],
  ["Lost water bodies (water in 1984, gone and built over by 2021)",
    <><A href="https://global-surface-water.appspot.com/">JRC Global Surface Water</A> v1.4, 1984-2021 (fetched 4 Dec 2026), with ESA WorldCover</>,
    "Source: EC JRC/Google; Pekel et al. (2016), Nature 540, 418-422. Free with attribution"],
  ["Checking our flow paths and the X-factor (not shown on the map)",
    <><A href="https://onemapdepts.gmda.gov.in/server/rest/services/flood_survey_2/MapServer">GMDA OneMap</A>, flood_survey_2: natural flow direction, watersheds, waterlogging survey points (fetched 4 Dec 2026)</>,
    "© Gurugram Metropolitan Development Authority. Licence not stated, so the data is used for checks only and not redistributed"],
  ["Base map: place and road names", <><A href="https://openfreemap.org/">OpenFreeMap</A>, <A href="https://openmaptiles.org/">OpenMapTiles</A></>, "© OpenMapTiles © OpenStreetMap contributors"],
  ["Base map: satellite imagery", <A href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri World Imagery</A>,
    "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community. Used here for a non-commercial pilot; a production deployment would need an Esri (ArcGIS) licence"],
  ["Flood event dates (district)", <><A href="https://zenodo.org/records/11275211">India Flood Inventory</A>, Saharia et al., IIT Delhi</>, "CC BY 4.0"],
  ["Waterlogging points on the map", <>MCG, Monsoon Preparedness: Waterlogging Hotspot Identification and Point of Contacts (place, ward, zone, landmark, cause, GPS as printed; contact names and numbers left out)</>,
    "Municipal Corporation of Gurugram, public notice. A few GPS typos fixed only with evidence (another row of the list, OpenStreetMap, or Wikidata), each shown on the point"],
  ["Simulator rain (IMD rain gauges)", <><A href="https://www.imdpune.gov.in/">IMD Pune</A> 0.25° gridded daily rainfall from rain gauges, read with imdlib; Pai et al. (2014), Mausam 65(1)</>,
    "India Meteorological Department. 2026 values are IMD's provisional realtime data"],
  ["MCG risk engine (colours of MCG's points, vulnerability on each point)",
    <>Agrim's flood_ml_engine: <A href="https://gpm.nasa.gov/data/imerg">NASA GPM IMERG V07</A> satellite rain, <A href="https://cds.climate.copernicus.eu/">ERA5-Land</A> soil moisture, SRTM terrain and ESA WorldCover via Google Earth Engine, MCG's 2025 hotspot list. Simulator: a replay on the IMERG rain recorded then. Live: the engine's ERA5 model on <A href="https://open-meteo.com/">Open-Meteo</A> forecasts (ECMWF IFS, GFS, ICON), inputs calibrated to its ERA5 training data</>,
    "IMERG: NASA, free; ERA5-Land © Copernicus Climate Change Service; SRTM: NASA/USGS; WorldCover CC BY 4.0; Open-Meteo CC BY 4.0. 2026 IMERG is the provisional early run"],
  ["Live weather on the map (now, 12 hours, 3 days)", <><A href="https://open-meteo.com/">Open-Meteo</A> forecast API, fetched in your browser when you open a place</>, "CC BY 4.0"],
  ["Place search", <><A href="https://photon.komoot.io/">Photon</A> (komoot), OpenStreetMap search</>, "© OpenStreetMap contributors, ODbL"],
  ["Routes and travel times", <><A href="https://project-osrm.org/">OSRM</A> on OpenStreetMap roads (public demo server)</>, "© OpenStreetMap contributors, ODbL. Typical road speeds, not live traffic"],
  ["Bandhwari village location", <><A href="https://www.wikidata.org/wiki/Q4854574">Wikidata Q4854574</A></>, "CC0"],
  ["Agrim Sathi's answers", <>An open model (openai/gpt-oss-120b) on <A href="https://groq.com/">Groq</A>, told to answer only from Agrim's data on each question</>,
    "Questions are sent to Groq to write the answer; nothing typed is stored by Agrim"],
  ["Residents' reports", <>Posted by residents on Agrim's Community page</>, "Unverified. Photos posted without hidden location data; phone numbers never shown"],
];

const NEWS: [string, string][] = [
  ["MCG's 155-point watch list and zones", "https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/"],
  ["MCG's 159 graded hotspots", "https://www.tribuneindia.com/news/gurugram/gurugram-flags-159-waterlogging-hotspots-ahead-of-monsoon-haryana-pushes-zero-flood-plan/"],
  ["Lok Sabha reply: the Aravalli to Najafgarh gradient, pumps, desilting", "https://www.tribuneindia.com/news/haryana/natural-gradient-between-aravallis-najafgarh-drain-behind-ggram-flooding-centre-in-ls"],
  ["MCG's 8-zone structure", "https://www.tribuneindia.com/news/delhi/mcg-expands-cluster-zone-system-to-boost-civic-services-in-gurugram/"],
  ["154 locations waterlogged after one storm", "https://www.tribuneindia.com/news/haryana/rain-unmasks-civic-lapses-gurugram-reports-waterlogging-at-154-locations"],
  ["District rain-gauge totals, 1 Sep 2025", "https://www.republicworld.com/amp/india/gurugram-rain-video-shows-submerged-roads-of-patel-nagar"],
];

const SOFTWARE = "FastAPI, Uvicorn, APScheduler, psycopg, pandas, NumPy, rasterio, pysheds, GeoPandas, Shapely, NetworkX, scikit-learn, XGBoost, React, Vite, TypeScript, Tailwind CSS, MapLibre GL";

export default function SourcesPage() {
  return (
    <div className="mx-auto max-w-[1360px] px-4 pb-20 pt-10 md:px-10 md:pt-14">
      <h1 className="h-page">Every number in Agrim comes from one of these sources, or is marked as illustrative.</h1>

      <section className="mt-12">
        <h2 className="h-sub">Data</h2>
        <div className="mt-4 hidden border-b border-rule pb-2 md:grid md:grid-cols-[240px_minmax(0,1fr)_minmax(0,1fr)] md:gap-6" role="presentation">
          <span className="label">What</span><span className="label">Source</span><span className="label">Licence</span>
        </div>
        <ul className="m-0 list-none border-t border-rule p-0 md:border-t-0">
          {DATA.map(([what, src, lic]) => (
            <li key={what} className="grid gap-1 border-b border-rule py-3.5 text-[15px] md:grid-cols-[240px_minmax(0,1fr)_minmax(0,1fr)] md:gap-6">
              <span className="font-semibold">{what}</span><span className="text-ink-2">{src}</span><span className="text-[13px] leading-relaxed text-muted">{lic}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-16" aria-labelledby="engine-eval">
        <h2 id="engine-eval" className="h-sub">MCG risk engine: alignment with past storms</h2>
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
          The live forecast colours on the map have not been evaluated.
        </p>
      </section>

      <section className="mt-16 grid grid-cols-[minmax(0,1fr)] gap-14 md:grid-cols-2">
        <div>
          <h2 className="h-sub">News and official statements used</h2>
          <ul className="m-0 mt-4 list-none space-y-2.5 border-t border-rule p-0 pt-4 text-[15px]">
            {NEWS.map(([t, u]) => <li key={u}><A href={u}>{t}</A></li>)}
          </ul>
          <h2 className="h-sub mt-10">Cost benchmarks (Sensors page)</h2>
          <ul className="m-0 mt-4 list-none space-y-2.5 border-t border-rule p-0 pt-4 text-[15px]">
            {COSTS.capital.filter((c) => c.basis === "sourced").map((c) => (
              <li key={c.id}>{c.url ? <A href={c.url}>{c.source}</A> : c.source}. <span className="text-muted">{c.cite}</span></li>
            ))}
            {COSTS.cross_checks.map((x) => <li key={x.text}><A href={x.url}>{x.text}</A>. <span className="text-muted">{x.cite}</span></li>)}
            {COSTS.running.filter((r) => r.basis === "sourced").map((r) => (
              <li key={r.id}>{r.url ? <A href={r.url}>{r.source}</A> : r.source}. <span className="text-muted">{r.cite}</span></li>
            ))}
            <li className="text-muted">Everything else in the cost table is the team's assumption and is labelled so.</li>
          </ul>
          <p className="mt-4 max-w-[65ch] text-[14px] leading-relaxed text-muted">
            The 48 candidate flood reports each carry their own article link (The Tribune, ThePrint / PTI, The Week / PTI,
            Careers360 / PTI, Republic World) and are reviewed by a person before use.
          </p>
        </div>
        <div className="space-y-10">
          <div>
            <h2 className="h-sub">Illustrative content (clearly marked)</h2>
            <ul className="m-0 mt-4 list-none space-y-2 border-t border-rule p-0 pt-4 text-[15px] text-ink-2">
              <li>Proposed sensor sites: labelled “Proposed, illustrative”.</li>
              <li>The Narsinghpur route tip in alerts: from the project brief's example.</li>
            </ul>
          </div>
          <dl className="m-0 grid gap-x-6 gap-y-4 border-t border-rule pt-4 text-[15px] md:grid-cols-[180px_minmax(0,1fr)]">
            <dt className="font-semibold">Open-source software</dt><dd className="m-0 text-ink-2">{SOFTWARE}.</dd>
            <dt className="font-semibold">Fonts</dt><dd className="m-0 text-ink-2">Noto Sans and Noto Sans Devanagari, SIL Open Font License.</dd>
            <dt className="font-semibold">Hosting</dt><dd className="m-0 text-ink-2">Vercel (web), Render (API), Neon (database), GitHub (code and scheduled jobs).</dd>
            <dt className="font-semibold">AI tools</dt><dd className="m-0 text-ink-2">AI tools used for research, drafting and code: Claude (Anthropic).</dd>
          </dl>
        </div>
      </section>
    </div>
  );
}
