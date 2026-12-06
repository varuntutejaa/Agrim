# Data sources

Every number Agrim shows must trace back to a row in this file, or be
labelled **Illustrative data** (and stored under `data/synthetic/` with
`is_synthetic = true`). Only free or public sources are used.

Status: **in use** = fetched by code today; **planned** = milestone noted.

## In use (milestone 1)

| # | Data | Source | Licence / terms | Fetched by | Notes |
|---|------|--------|-----------------|-----------|-------|
| 1 | Hourly rainfall forecast, ~2 km grid over Gurugram, past 3 + next 3 days | [Open-Meteo Forecast API](https://open-meteo.com/en/docs): models `ecmwf_ifs` (ECMWF IFS), `gfs_seamless` (NOAA GFS), `icon_seamless` (DWD ICON) | CC BY 4.0, free for non-commercial use ([terms](https://open-meteo.com/en/terms)) | `pipeline/fetch_rain_forecast.py` | See "Resolution caveat" below |
| 2 | Hourly historical rainfall, Jun–Sep 2018 onward, at each hotspot | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api): `ecmwf_ifs` (IFS analysis, ~9 km, from 2017) and `era5` (ECMWF ERA5 reanalysis, ~25 km) | CC BY 4.0; ERA5 © Copernicus Climate Change Service | `pipeline/fetch_rain_history.py` | ERA5-Land returns no precipitation for Gurugram on Open-Meteo (checked 8 Nov 2026), so it is not used |
| 3 | Hotspot coordinates (geocoded) | [OSM Nominatim](https://nominatim.org/) search, then [Overpass API](https://overpass-api.de/) name search | © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright); [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) (max 1 request/s, cached) | `pipeline/geocode_hotspots.py` | Every pin is unverified until a team member checks it (`verified = yes`). The geocoder's match is stored in `geocode_label` |
| 4 | Basemap: place and road names | [OpenFreeMap](https://openfreemap.org/) "positron" style, built on [OpenMapTiles](https://openmaptiles.org/) | Free, no key; attribution © OpenMapTiles © OpenStreetMap contributors | `web/src/components/HotspotMap.tsx` | Only the names are shown, in white over the satellite imagery |
| 4a | Basemap: satellite imagery | [Esri World Imagery](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9) tiles | No key; attribution "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community", shown on the map | `web/src/components/HotspotMap.tsx` (switch in `web/src/mapColors.ts`, `BASEMAP`) | Since 4 Dec 2026. Set `BASEMAP = "light"` for the plain street map |
| 4b | Drains and culverts, water bodies, underpasses, flyovers, highway service lanes, road network | OpenStreetMap via [Overpass](https://overpass-api.de/) (fetched 4 Dec 2026) | © OpenStreetMap contributors, ODbL | `pipeline/fetch_osm_extended.py` | Service lanes are a rule of thumb (named, or running alongside a motorway/trunk); see the script |
| 4c | Lost water bodies | [JRC Global Surface Water](https://global-surface-water.appspot.com/) v1.4 (1984-2021), occurrence and transitions, from Google's public bucket (fetched 4 Dec 2026) | Source: EC JRC/Google; Pekel et al. (2016) Nature 540, 418-422; free with attribution | `pipeline/fetch_gsw.py` | Lost = water in 1984, gone by 2021 (classes 3, 6), and >= 50% built up today (WorldCover) |
| 4d | Bare-earth elevation | [FABDEM V1-2](https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn), Hawker et al. (2022), University of Bristol | CC BY-NC-SA 4.0, **non-commercial**; contains Copernicus DEM data | `pipeline/fetch_fabdem.py` | Used by `pipeline/terrain_metrics.py` when downloaded; otherwise Copernicus with a building correction. The ground model used is recorded in `data/network/x_factor_meta.json` |
| 4e | Validation only (not shown or redistributed) | [GMDA OneMap](https://onemapdepts.gmda.gov.in/server/rest/services/flood_survey_2/MapServer) `flood_survey_2`: natural flow direction, watersheds, waterlogging survey points (fetched 4 Dec 2026) | © GMDA; licence not stated, raw files gitignored | `pipeline/fetch_gmda.py` | Used in docs/VALIDATION_GMDA.md and docs/X_FACTOR.md; only derived numbers are published |

## Compiled by the team

| Data | File | Source of each row |
|------|------|--------------------|
| Hotspot names (seed list of 21) | `data/hotspots_seed.csv` | Seed list in the project brief. **TODO:** add the news article or MCG notice that names each hotspot, in the `notes` column. |
| MCG's full list of 159 hotspots | `data/hotspots.csv` (later) | **TODO:** MCG document / RTI reply, with link and date |
| Route tip for Narsinghpur alerts | `data/hotspot_tips.csv` | The project brief's example alert ("Use NH-48 main carriageway"); other hotspots get a generic tip until the team adds sourced ones |
| MCG zones for 10 hotspots | `data/hotspots.csv` (`zone`) | [The Tribune, 31 Jul 2026](https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/): localities on MCG's 155-point watch list named by zone (VI, III, VII) |
| MCG data not yet released | `docs/DATA_REQUIREMENTS.md` | What we'd request, with evidence each item exists (Tribune 2025–2026, Lok Sabha reply via Tribune, Republic World) |
| Gurugram flood event dates (district level) | `data/external/ifi_gurugram_events.csv` | India Flood Inventory-Impacts v3, Saharia et al., IIT Delhi, [Zenodo 11275211](https://zenodo.org/records/11275211), CC-BY-4.0. Subset for Gurugram via `python -m pipeline.fetch_ifi`. Used only to find dates for hotspot-level news searches |
| Candidate flood reports (not yet labels) | `data/incidents_candidates.csv` | Found in news coverage (The Tribune, ThePrint/PTI, The Week/PTI, Careers360/PTI, Republic World), each row with its URL and what the article says. Become labels only after a team member reviews them (`python -m pipeline.review_candidates`) |
| Flood incidents (training labels) | `data/incidents.csv` | Each row carries its own `source_url` (news report etc.). Never invented. Add rows with `python -m pipeline.add_incident` |

## In use (milestone 2)

| # | Data | Source | Licence / terms | Fetched by | Notes |
|---|------|--------|-----------------|-----------|-------|
| 5 | Ground height, 30 m | [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/), read from the public AWS bucket `copernicus-dem-30m` (tiles N28 E076, N28 E077) | © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the EU and ESA; free licence | `pipeline/fetch_dem.py` | Surface model (includes roofs/trees); see docs/NETWORK.md |
| 6 | Drains, streams, canals | OpenStreetMap via [Overpass API](https://overpass-api.de/) (`waterway=drain/canal/river/stream/ditch`) | © OpenStreetMap contributors, ODbL | `pipeline/fetch_osm.py` | Incomplete and mostly unnamed in Gurugram |
| 7 | Built-up share | [ESA WorldCover](https://esa-worldcover.org/) 10 m v200 (2021), read from ESA's public AWS bucket (tile N27E075) | © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021), CC BY 4.0 | `pipeline/fetch_landcover.py` | Class 50 = built-up |

Derived from source 2 by `model/climatology.py`: each hotspot's ECMWF
monsoon rain record 2018–2026 as percentiles (`data/model/rain_climatology.csv`),
used to judge how unusual a forecast is. See [MODEL.md](MODEL.md).
Also derived from source 2 by `model/replay.py`: per-day rain at each hotspot
for the simulator's replays (`data/model/replay_days.csv`). This is model rain,
labelled as such in the UI, not rain-gauge readings.

**Simulator mode (the website's date set to a past day)** uses IMD rain-gauge
rain instead: India Meteorological Department 0.25° gridded daily rainfall,
built from IMD's rain-gauge network, downloaded with `imdlib` from IMD Pune
(final yearly files 2018–2025; realtime daily files for Jun–Sep 2026, provisional
until IMD's final release). `pipeline/imd_rain.py` keeps the cells around
Gurugram district and each cell's 2018–2025 monsoon percentiles in
`data/model/imd_rain.json`. IMD's rain day D is the 24 h ending 08:30 IST on D.
Source: Pai et al. (2014), *Mausam* 65(1), 1–18.

**The MCG flood-risk engine** (`flood_ml_engine/`, served by `api/engine.py`) brings its own
data, documented in `flood_ml_engine/README.md` and `flood_ml_engine/docs/`: NASA GPM IMERG V07
half-hourly satellite rain (2026 is the provisional early run), ERA5-Land soil moisture
(© Copernicus Climate Change Service), SRTM terrain and ESA WorldCover (via Google Earth Engine),
and MCG's 2025 monsoon hotspot list (the PDF is in `flood_ml_engine/data/source/`). Live, the engine's ERA5 model
runs on Open-Meteo forecasts (ECMWF IFS, GFS, ICON; CC BY 4.0), calibrated against Open-Meteo's archive of
past forecasts (`api/engine_live.py`, `docs/ENGINE_LIVE_CALIBRATION.md`).

Fonts (self-hosted via npm @fontsource): Noto Sans and Noto Sans Devanagari,
both under the SIL Open Font License.

Derived from 5–7 by `pipeline/build_network.py`: flow directions, catchments,
hotspot links, critical-node ranking and terrain features (`data/network/`).
Method and limits: [NETWORK.md](NETWORK.md).

Derived from the network by `pipeline/critical_nodes.py`: outfalls ranked by
hotspots served and the 80% priority set (`data/network/critical_nodes.geojson`).

## Live map, community and Agrim Sathi (December 2026)

| What | Source | Licence / note |
|---|---|---|
| Waterlogging points on the map (157) | MCG, Monsoon Preparedness: Waterlogging Hotspot Identification and Point of Contacts (`data/mcg_hotspots.csv`; contact names and numbers left out) | Public MCG notice. GPS as printed; typos fixed only with evidence in `data/mcg_gps_fixes.csv` (another row of the list, OpenStreetMap, or Wikidata) |
| Live weather in the place panel | Open-Meteo forecast API, fetched in the visitor's browser | CC BY 4.0 |
| Place search (top bar, community form, trips) | Photon (komoot), OpenStreetMap | © OpenStreetMap contributors, ODbL |
| Routes and travel times | OSRM public demo server on OpenStreetMap roads | © OpenStreetMap contributors, ODbL. Typical speeds, not live traffic |
| Bandhwari village centre | Wikidata Q4854574 | CC0 |
| Agrim Sathi answers | openai/gpt-oss-120b on Groq, grounded in Agrim's data per question | Questions go to Groq; nothing typed is stored by Agrim |
| Residents' reports | Agrim's Community page | Unverified; never part of the training data |

## Illustrative (marked in the UI, `is_synthetic = true`)

| Data | File | How it was made |
|------|------|-----------------|
| Proposed sensor sites: 25 rain gauges, 43 drain-level sensors, 8 underpass monitors | `data/synthetic/proposed_sensors.geojson` | `pipeline/propose_sensors.py`: rain gauges by k-means over hotspots and catchments; drain sensors at outfalls, then link midpoints and exit paths (from the network above); underpass monitors at OpenStreetMap underpasses (Overpass: `tunnel=yes` roads or "underpass" in the name) nearest to hotspots, one per underpass, ≥ 500 m apart. **Proposals, not installed sensors**; labelled "Proposed · illustrative" on the map |
| Simulated storms, replays and blocked drains | (computed on request) | `model/simulate.py`; always labelled EXERCISE / अभ्यास |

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

| Milestone | Data | Source |
|-----------|------|--------|
| 3+ | Ground-truth rainfall (optional cross-check) | IMD gridded rainfall (0.25°, daily) from [IMD Pune](https://www.imdpune.gov.in/); IMD AWS station data if obtainable |
| any | MCG stormwater drain map | MCG (to request); would be burned into the DEM like the OSM drains |

## Resolution caveat (read before pitching "rain per hotspot")

The forecast grid points are ~2 km apart, but the models behind them are
coarser: ECMWF IFS ~9 km, DWD ICON global ~13 km, NOAA GFS ~25 km
(approximate; see each model's page on Open-Meteo). Neighbouring grid
points therefore often get identical numbers.

Measured on the 2025 monsoon history (19 located hotspots):
- ECMWF IFS gave **5 distinct rain series** across the 19 hotspots.
- ERA5 gave **1** (the same series for the whole city).
- For 31 Jul 2025 the IFS daily total ranged 25.2–29.5 mm across hotspots.

So "each hotspot uses rainfall for its own small area" means "for its model
grid cell, about 9 km across". Spatial detail *within* a cell comes from the
terrain/drainage network (milestone 2), not from the rainfall.
Model rainfall can also be well below what a rain gauge records in a short
convective burst; compare against IMD figures before quoting event totals.
