# Data sources

Every number Agrim shows must trace back to a row in this file, or be labelled **Illustrative data** (and stored under
`data/synthetic/` with `is_synthetic = true`). Only free or public sources are used.

Flood risk has one source: the MCG risk engine. Everything else here is weather information, geography, places,
routes or reports, and none of it changes a risk level.

## The risk engine (the only source of flood risk)

The MCG flood-risk engine (`flood_ml_engine/`, served by `api/engine.py` and `api/engine_live.py`) brings its own data,
documented in `flood_ml_engine/README.md` and `flood_ml_engine/docs/`. Agrim uses its trained models and configs as
built: nothing is retrained or changed. Method: [MODEL.md](MODEL.md).

| Data | Source | Licence / terms | Used for |
|---|---|---|---|
| Half-hourly satellite rain, 2023–2026 (2026 is the provisional early run) | NASA GPM IMERG V07 | NASA open data | The storm replay (simulator); the IMERG thresholds |
| Soil moisture | ERA5-Land | © Copernicus Climate Change Service | The replay's wet-ground factor |
| Terrain and built-up land at each spot | SRTM; ESA WorldCover 2021 (via Google Earth Engine) | NASA/USGS public domain; CC BY 4.0 | Static vulnerability |
| MCG's 2025 monsoon hotspot list | MCG, Monsoon Preparedness: Waterlogging Hotspot Identification and Point of Contacts (the PDF is in `flood_ml_engine/data/source/`) | Public MCG notice | The 155 spots, their ward, zone and recorded cause |
| Past storms | The engine's flood-event file (`flood_ml_engine/data/events/historical_flood_events.csv`), every row linked to its source | News reports and official statements, cited per row | Evaluation figures only (`scripts/engine_metrics.py`) |

### Live forecasts for the engine

| Data | Source | Licence / terms | Fetched by |
|---|---|---|---|
| Hourly rain and 0–7 cm soil moisture, the next 4 days and the 8 days before, at the engine's 5 rain cells | [Open-Meteo Forecast API](https://open-meteo.com/en/docs): `ecmwf_ifs` (ECMWF IFS), `gfs_seamless` (NOAA GFS), `icon_seamless` (DWD ICON) | CC BY 4.0, free for non-commercial use ([terms](https://open-meteo.com/en/terms)) | `api/engine_live.py` (scheduled by `.github/workflows/forecast.yml`) |
| Past forecasts, to calibrate the forecast models to the engine's ERA5 inputs | [Open-Meteo Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api) | CC BY 4.0 | `scripts/engine_live_calibration.py` ([ENGINE_LIVE_CALIBRATION.md](ENGINE_LIVE_CALIBRATION.md)) |

## Weather information (not used for risk)

| Data | Source | Licence / terms | Where |
|---|---|---|---|
| Rain-gauge rain in the simulator's weather panels | India Meteorological Department 0.25° gridded daily rainfall from IMD's rain-gauge network, downloaded with `imdlib` from [IMD Pune](https://www.imdpune.gov.in/) (final yearly files 2018–2025; realtime daily files for Jun–Sep 2026, provisional until IMD's final release). Pai et al. (2014), *Mausam* 65(1), 1–18 | Public IMD data | `pipeline/imd_rain.py` → `data/model/imd_rain.json`. IMD's rain day D is the 24 h ending 08:30 IST on D |
| Live weather in the place panel | Open-Meteo Forecast API, fetched in the visitor's browser | CC BY 4.0 | `web/src/live/weather.ts` |

## Map, places, routes, Sathi and reports

| What | Source | Licence / note |
|---|---|---|
| Waterlogging points on the map (157) | MCG's monsoon list (`data/mcg_hotspots.csv`; contact names and numbers left out) | Public MCG notice. GPS as printed; typos fixed only with evidence in `data/mcg_gps_fixes.csv` (another row of the list, OpenStreetMap, or Wikidata). How points join the engine's spots: [ENGINE_MAPPING_AUDIT.md](ENGINE_MAPPING_AUDIT.md) |
| Basemap: satellite imagery | [Esri World Imagery](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9) tiles | No key; attribution "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community", shown on the map |
| Basemap: place and road names | [OpenFreeMap](https://openfreemap.org/), built on [OpenMapTiles](https://openmaptiles.org/) | Free, no key; © OpenMapTiles © OpenStreetMap contributors |
| Place search (top bar, community form, trips) | Photon (komoot), OpenStreetMap, and [Overture Maps Places](https://docs.overturemaps.org/guides/places/) | © OpenStreetMap contributors (ODbL) and [Overture Maps Foundation and its upstream providers](https://docs.overturemaps.org/attribution/#places) (CDLA Permissive 2.0 and CC0) |
| Routes and travel times | OSRM public demo server on OpenStreetMap roads | © OpenStreetMap contributors, ODbL. Free-flow times: no traffic, signals or waterlogging delay |
| Underpasses named in citizen alerts | OpenStreetMap via Overpass (`web/public/layers/underpasses.geojson`, from `pipeline/fetch_osm_extended.py`) | © OpenStreetMap contributors, ODbL. Unnamed ones are described as "Unnamed underpass near …" |
| Bandhwari village centre | Wikidata Q4854574 | CC0 |
| Agrim Sathi answers | openai/gpt-oss-120b on Groq, grounded per question in the engine's levels and Agrim's data | Questions go to Groq; nothing typed is stored by Agrim |
| Residents' reports | Agrim's Community page | Unverified; never used for risk levels |
| Fonts | Noto Sans and Noto Sans Devanagari (self-hosted via npm @fontsource) | SIL Open Font License |

The Overture place index is a named-place extract clipped to Gurugram district. The browser loads it on the first place search. To refresh it, use the Overture CLI and the same release number in both commands.

```sh
overturemaps download --release 2026-11-18.0 --bbox=76.62,28.17,77.27,28.57 -f geojson --type=place -o /tmp/gurugram-places.geojson
python scripts/web_places.py /tmp/gurugram-places.geojson --release 2026-11-18.0
```

## Geography (kept; not used for risk)

| # | Data | Source | Licence / terms | Fetched by | Used for |
|---|------|--------|-----------------|-----------|----------|
| G1 | Ground height, 30 m | [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/), public AWS bucket `copernicus-dem-30m` (tiles N28 E076, N28 E077) | © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the EU and ESA; free licence | `pipeline/fetch_dem.py` | The drainage network ([NETWORK.md](NETWORK.md)) behind the proposed sensor sites |
| G2 | Drains, streams, canals | OpenStreetMap via [Overpass API](https://overpass-api.de/) (`waterway=drain/canal/river/stream/ditch`) | © OpenStreetMap contributors, ODbL | `pipeline/fetch_osm.py` | The drainage network. Incomplete and mostly unnamed in Gurugram |
| G3 | Built-up share | [ESA WorldCover](https://esa-worldcover.org/) 10 m v200 (2021), ESA's public AWS bucket (tile N27E075) | © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021), CC BY 4.0 | `pipeline/fetch_landcover.py` | The drainage network; lost water bodies |
| G4 | Drains and culverts, water bodies, underpasses, flyovers, highway service lanes, road network | OpenStreetMap via Overpass (fetched 4 Dec 2026) | © OpenStreetMap contributors, ODbL | `pipeline/fetch_osm_extended.py` | Underpasses in citizen alerts; terrain metrics |
| G5 | Lost water bodies | [JRC Global Surface Water](https://global-surface-water.appspot.com/) v1.4 (1984-2021), from Google's public bucket (fetched 4 Dec 2026) | Source: EC JRC/Google; Pekel et al. (2016) Nature 540, 418-422; free with attribution | `pipeline/fetch_gsw.py` | Kept in `data/network/lost_water.geojson`; not shown on the current map |
| G6 | Bare-earth elevation | [FABDEM V1-2](https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn), Hawker et al. (2022), University of Bristol | CC BY-NC-SA 4.0, **non-commercial**; contains Copernicus DEM data | `pipeline/fetch_fabdem.py` | `pipeline/terrain_metrics.py` when downloaded (the ground model used is recorded in `data/dem/terrain/meta.json`) |
| G7 | GMDA OneMap `flood_survey_2`: natural flow direction, watersheds, waterlogging survey points (fetched 4 Dec 2026) | [GMDA OneMap](https://onemapdepts.gmda.gov.in/server/rest/services/flood_survey_2/MapServer) | © GMDA; licence not stated, raw files gitignored | `pipeline/fetch_gmda.py` | Not shown or redistributed. It checked Agrim's earlier terrain work, which is in Git history |

Derived from G1–G3 by `pipeline/build_network.py`: flow directions, catchments, hotspot links, critical-node ranking
and terrain features (`data/network/`), for the spots of Agrim's first, shorter hotspot list. Method and limits:
[NETWORK.md](NETWORK.md). Derived from the network by `pipeline/critical_nodes.py`: outfalls ranked by hotspots served
(`data/network/critical_nodes.geojson`).

## Compiled by the team

| Data | File | Source of each row |
|------|------|--------------------|
| Agrim's first, shorter hotspot list (21, from the project brief's seed list and news) | `data/hotspots_seed.csv`, `data/hotspots.csv` | Seed list in the project brief; pins from OpenStreetMap geocoding (unverified until checked). Not used for risk: the map and the engine use MCG's list |
| MCG zones for 10 of those spots | `data/hotspots.csv` (`zone`) | [The Tribune, 31 Jul 2026](https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/): localities on MCG's 155-point watch list named by zone (VI, III, VII) |
| MCG data not yet released | `docs/DATA_REQUIREMENTS.md` | What we'd request, with evidence each item exists (Tribune 2025–2026, Lok Sabha reply via Tribune, Republic World) |
| Gurugram flood event dates (district level) | `data/external/ifi_gurugram_events.csv` | India Flood Inventory-Impacts v3, Saharia et al., IIT Delhi, [Zenodo 11275211](https://zenodo.org/records/11275211), CC-BY-4.0. Subset for Gurugram via `python -m pipeline.fetch_ifi`. Used only to find dates for hotspot-level news searches |
| Candidate flood reports (not yet records) | `data/incidents_candidates.csv` | Found in news coverage (The Tribune, ThePrint/PTI, The Week/PTI, Careers360/PTI, Republic World), each row with its URL and what the article says. Become records only after a team member reviews them ([REVIEWING_NEWS_REPORTS.md](REVIEWING_NEWS_REPORTS.md)) |
| Documented flooding on the first list's spots | `data/incidents.csv` | Each row carries its own `source_url`. Never invented. Not used by the engine or its published figures |

## Illustrative (marked, `is_synthetic = true`)

| Data | File | How it was made |
|------|------|-----------------|
| Proposed sensor sites: 25 rain gauges, 43 drain-level sensors, 8 underpass monitors | `data/synthetic/proposed_sensors.geojson` | `pipeline/propose_sensors.py`: rain gauges by k-means over hotspots and catchments; drain sensors at outfalls, then link midpoints and exit paths (from the network above); underpass monitors at OpenStreetMap underpasses nearest to hotspots, one per underpass, ≥ 500 m apart. **Proposals, not installed sensors**, sited around the first list's spots ([SENSORS.md](SENSORS.md)) |

The simulator is not illustrative: it is the engine run on rain that was recorded, always labelled a historical storm
replay. Drills on it are marked EXERCISE / अभ्यास.

## Cost benchmarks (docs/SENSORS.md, Sensors page)

Figures are in `web/src/costs.json` (Base case of the team's financial model).
Every other cost row is the team's assumption and is labelled "Assumption".

| Figure | Source |
|--------|--------|
| Drain-level sensor, ₹2.32 lakh each (₹2.32 crore for 100 gauges in Mumbai, including installation and 3 years' maintenance) | [Free Press Journal, 25 Aug 2022](https://www.freepressjournal.in/mumbai/mumbai-to-tackle-waterlogging-bmc-installs-automated-flood-gauges) |
| Underpass LiDAR monitor, ₹3.25 lakh (midpoint of ₹3 to 3.5 lakh per unit, Mumbai BMC) | [Free Press Journal, 3 Nov 2025](https://www.freepressjournal.in/mumbai/mumbai-bmc-plans-to-set-up-lidar-based-flood-detection-system-at-citys-chronic-waterlogging-spots-like-hindmata-gandhi-market-andheri-subway) |
| Transactional SMS, ₹0.10 to ₹0.18 per message (₹0.15 used) | [Message Central, May 2026](https://www.messagecentral.com/blog/a2p-sms-pricing-india) |
| Cross-check: about ₹3 crore for water sensors with boom barriers at 19 underpasses (Ahmedabad) | [Gujarat Samachar, 31 Jan 2025](https://english.gujaratsamachar.com/news/gujarat/water-sensors-to-be-installed-in-19-underpasses-in-ahmedabad) |

## Planned

| Data | Source |
|------|--------|
| Rain gauge readings, live and since 2018 | MCG / district administration; IMD AWS station data if obtainable (DATA_REQUIREMENTS.md, D3) |
| Post-storm records for every watched point | MCG field reports (DATA_REQUIREMENTS.md, D2) |
| MCG stormwater drain map | MCG (to request); would be burned into the DEM like the OSM drains |

## Resolution caveat (read before pitching "rain per spot")

The engine reads rain on cells of 0.1° (about 10 km across). MCG's 131 rated spots fall in **5 cells**, for the
satellite replay and for the live forecasts alike (`flood_ml_engine/data/mappings/`). Spots in the same cell get the same
rain; the differences between them come from their vulnerability, not from the rain.

The forecast models behind the live outlook are coarser still: ECMWF IFS ~9 km, DWD ICON global ~13 km, NOAA GFS
~25 km (approximate; see each model's page on Open-Meteo). Model and satellite rain can also be well below what a rain
gauge records in a short convective burst; compare against gauge figures before quoting event totals.
