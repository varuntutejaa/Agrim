// Every data source and credit in one place (full detail: docs/SOURCES.md).
import type { ReactNode } from "react";

import { COSTS } from "../../costs";

const A = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className="link">{children}</a>
);

const DATA: [string, ReactNode, string][] = [
  ["Flood risk (every level, colour and count on the site)",
    <>Agrim's MCG flood-risk engine (flood_ml_engine): <A href="https://gpm.nasa.gov/data/imerg">NASA GPM IMERG V07</A> satellite rain (storm replay),
      <A href="https://cds.climate.copernicus.eu/">ERA5-Land</A> rain and soil moisture (the live model's training data), SRTM terrain and ESA WorldCover
      via Google Earth Engine, MCG's 2025 hotspot list; Isolation Forest and K-Means from scikit-learn. Method and past-storm figures:{" "}
      <a className="link" href="#/about/method">How risk is worked out</a></>,
    "IMERG: NASA, free; ERA5-Land © Copernicus Climate Change Service; SRTM: NASA/USGS; WorldCover CC BY 4.0. 2026 IMERG is the provisional early run"],
  ["Live risk: rain forecasts, the 7 days before, soil moisture", <><A href="https://open-meteo.com/">Open-Meteo</A> forecast API: ECMWF IFS, NOAA GFS, DWD ICON</>, "CC BY 4.0"],
  ["Matching the forecasts to the engine's training data",
    <><A href="https://open-meteo.com/en/docs/historical-forecast-api">Open-Meteo Historical Forecast API</A>: archived ECMWF IFS, GFS and ICON forecasts, June to September 2023–25</>,
    "CC BY 4.0"],
  ["Waterlogging points on the map", <>MCG, Monsoon Preparedness: Waterlogging Hotspot Identification and Point of Contacts (place, ward, zone, landmark, cause, GPS as printed; contact names and numbers left out)</>,
    "Municipal Corporation of Gurugram, public notice. A few GPS typos fixed only with evidence (another row of the list, OpenStreetMap, or Wikidata), each shown on the point"],
  ["Past storms the engine is compared with",
    <>The engine's flood-event file (flood_ml_engine/data/events): 219 rows from 28 public sources, including news quoting MCG, GMDA, the
      Deputy Commissioner and Traffic Police, The Tribune, ThePrint, Business Today, Hindustan Times, and IANS and PTI wire copy; every row links its source</>,
    "Quoted for checking only. Matched to MCG's spots by the team; unverified unless marked"],
  ["Weather panels in the storm replay (IMD rain gauges)", <><A href="https://www.imdpune.gov.in/">IMD Pune</A> 0.25° gridded daily rainfall from rain gauges, read with imdlib; Pai et al. (2014), Mausam 65(1)</>,
    "India Meteorological Department. 2026 values are IMD's provisional realtime data. Weather information only: not used for risk"],
  ["Live weather on the map (now, 12 hours, 3 days)", <><A href="https://open-meteo.com/">Open-Meteo</A> forecast API, fetched in your browser when you open a place</>, "CC BY 4.0"],
  ["Drains and culverts, water bodies, roads, underpasses, flyovers, service lanes, place search",
    <><A href="https://www.openstreetmap.org/copyright">OpenStreetMap</A> via Nominatim and Overpass (fetched 4 Dec 2026)</>, "© OpenStreetMap contributors, ODbL"],
  ["Lost water bodies (water in 1984, gone and built over by 2021)",
    <><A href="https://global-surface-water.appspot.com/">JRC Global Surface Water</A> v1.4, 1984-2021 (fetched 4 Dec 2026), with ESA WorldCover</>,
    "Source: EC JRC/Google; Pekel et al. (2016), Nature 540, 418-422. Free with attribution"],
  ["Elevation (drainage network behind the proposed sensor sites)", <><A href="https://registry.opendata.aws/copernicus-dem/">Copernicus DEM GLO-30</A></>, "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA"],
  ["Built-up land", <><A href="https://esa-worldcover.org/">ESA WorldCover 2021</A></>, "© ESA WorldCover project / Copernicus Sentinel data, CC BY 4.0"],
  ["Base map: place and road names", <><A href="https://openfreemap.org/">OpenFreeMap</A>, <A href="https://openmaptiles.org/">OpenMapTiles</A></>, "© OpenMapTiles © OpenStreetMap contributors"],
  ["Base map: satellite imagery", <A href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri World Imagery</A>,
    "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community. Used here for a non-commercial pilot; a production deployment would need an Esri (ArcGIS) licence"],
  ["Place search", <><A href="https://photon.komoot.io/">Photon</A> (komoot), OpenStreetMap search, and a local index from <A href="https://docs.overturemaps.org/attribution/#places">Overture Maps Foundation</A></>, "OpenStreetMap (ODbL), Overture Places (CDLA Permissive 2.0 and CC0)"],
  ["Routes and travel times", <><A href="https://project-osrm.org/">OSRM</A> on OpenStreetMap roads (public demo server)</>, "© OpenStreetMap contributors, ODbL. Free-flow times: no traffic, signals or waterlogging delay"],
  ["Bandhwari village location", <><A href="https://www.wikidata.org/wiki/Q4854574">Wikidata Q4854574</A></>, "CC0"],
  ["Agrim Sathi's answers", <>An open model (openai/gpt-oss-120b) on <A href="https://groq.com/">Groq</A>, told to answer only from Agrim's data on each question</>,
    "Questions are sent to Groq to write the answer; nothing typed is stored by Agrim"],
  ["Residents' reports", <>Posted by residents on Agrim's Community page</>, "Unverified unless MCG staff mark them verified. Photos posted without hidden location data; phone numbers never shown"],
];

const NEWS: [string, string][] = [
  ["MCG's 155-point watch list and zones", "https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/"],
  ["MCG's 159 graded hotspots", "https://www.tribuneindia.com/news/gurugram/gurugram-flags-159-waterlogging-hotspots-ahead-of-monsoon-haryana-pushes-zero-flood-plan/"],
  ["Lok Sabha reply: the Aravalli to Najafgarh gradient, pumps, desilting", "https://www.tribuneindia.com/news/haryana/natural-gradient-between-aravallis-najafgarh-drain-behind-ggram-flooding-centre-in-ls"],
  ["MCG's 8-zone structure", "https://www.tribuneindia.com/news/delhi/mcg-expands-cluster-zone-system-to-boost-civic-services-in-gurugram/"],
  ["154 locations waterlogged after one storm", "https://www.tribuneindia.com/news/haryana/rain-unmasks-civic-lapses-gurugram-reports-waterlogging-at-154-locations"],
  ["District rain-gauge totals, 1 Sep 2025", "https://www.republicworld.com/amp/india/gurugram-rain-video-shows-submerged-roads-of-patel-nagar"],
];

const SOFTWARE = "FastAPI, Uvicorn, APScheduler, psycopg, pandas, NumPy, SciPy, scikit-learn, joblib, rasterio, pysheds, GeoPandas, Shapely, NetworkX, React, Vite, TypeScript, Tailwind CSS, MapLibre GL";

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
        </div>
        <div className="space-y-10">
          <div>
            <h2 className="h-sub">Illustrative content (clearly marked)</h2>
            <ul className="m-0 mt-4 list-none space-y-2 border-t border-rule p-0 pt-4 text-[15px] text-ink-2">
              <li>Proposed sensor sites: labelled “Proposed, illustrative”.</li>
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
