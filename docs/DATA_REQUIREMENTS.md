# Data Agrim needs, and what it assumes

Agrim runs today on **public data only**. Its flood risk comes from one place, the MCG risk engine
(`flood_ml_engine/`, docs/MODEL.md), used as built: Agrim does not retrain or change it. Where the Municipal
Corporation of Gurugram (MCG) or GMDA holds better data that isn't published, this document does four things for
each item:

- states what we assume;
- shows evidence that the data already exists;
- gives the format we'd accept;
- says what improves when it arrives and what Agrim does without it.

**Nothing in Agrim depends on data that doesn't or can't exist.** One item, a sensor network, doesn't exist yet. It
is listed separately as an optional proposal, and Agrim works without it.

The website's About > Data & assumptions page is the short version of this file; keep the two in step.

---

## 1. What runs today on public data

| Capability | Public source | Where |
|---|---|---|
| Live risk: hourly rain from 3 weather models for the next 48 h, and the 7 days before | Open-Meteo (ECMWF IFS, GFS, ICON); soil moisture from ECMWF | `api/engine_live.py` |
| Storm replay: rain recorded by satellite every half hour, 2023 to 2026 | NASA GPM IMERG V07, with ERA5-Land soil moisture | `api/engine.py`, `flood_ml_engine/data/weather/` |
| The risk engine: vulnerability profiles (K-Means), static vulnerability, anomaly model (Isolation Forest), hazard, warning matrix | Trained models and configs of the MCG risk engine | `flood_ml_engine/` |
| MCG's monsoon list: 155 waterlogging spots with ward, zone and recorded cause (157 points on the map) | MCG public notice (contact names and numbers left out) | `data/mcg_hotspots.csv`, `web/public/layers/mcg_points.json` |
| Each spot's terrain and built-up land | SRTM elevation, ESA WorldCover 2021 | `flood_ml_engine/data/hotspots/` |
| Rain-gauge totals on the replay days (weather panels only, not used for risk) | IMD gridded rainfall from rain gauges | `pipeline/imd_rain.py` |
| Past storms to compare with: news reports matched to MCG's spots | The engine's flood-event file, every row linked to its source | `flood_ml_engine/data/events/historical_flood_events.csv` |
| Drainage network behind the proposed sensor sites | Copernicus DEM, OpenStreetMap drains, ESA WorldCover | `pipeline/build_network.py` |

The drainage direction Agrim computed for the sensor proposal (from the Aravalli side north-west toward the
Najafgarh drain) matches what the Centre told the Lok Sabha: the Aravallis lie east, the Najafgarh drain north-west,
with about a 78 m drop
([Tribune, 8 Aug 2025](https://www.tribuneindia.com/news/haryana/natural-gradient-between-aravallis-najafgarh-drain-behind-ggram-flooding-centre-in-ls)).

---

## 2. Data we'd ask MCG / GMDA for

Each item has a header-only template in `data/templates/`. D1 and D2 can be imported today with
`python -m pipeline.import_mcg`; neither import changes the risk engine.

| # | Data | Evidence it exists | What it adds | Without it |
|---|---|---|---|---|
| **D1** | **Checked locations for every listed spot**, and the cause where none is recorded | MCG lists 159 hotspots graded 4 extremely critical / 39 critical / 56 moderate / 60 low ([Tribune, 19 Apr 2026](https://www.tribuneindia.com/news/gurugram/gurugram-flags-159-waterlogging-hotspots-ahead-of-monsoon-haryana-pushes-zero-flood-plan/)); 155 points under 24-hour watch with a named officer for each ([Tribune, 31 Jul 2026](https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/)) | All 155 spots rated, not 131; a firm vulnerability score for the 13 spots with no recorded cause | 22 spots with unchecked coordinates and 2 with none are shown grey, not rated |
| **D2** | **Post-storm records**: for each storm, every watched point: waterlogged or clear, depth, hours (the field reports with geotagged photos) | 154 locations reported waterlogged after one storm ([Tribune, 26 May 2025](https://www.tribuneindia.com/news/haryana/rain-unmasks-civic-lapses-gurugram-reports-waterlogging-at-154-locations)); 155 points after ~225 mm ([NewKerala, 9 Aug 2026](https://www.newkerala.com/news/a/gurugram-identifies-155-waterlogging-prone-points-municipal-corporation-gurugram-984.htm)); field staff file geotagged reports to the control room ([Tribune, 31 Jul 2026](https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/)) | **The ground truth the engine has never had**: how often a warning was right, a false-alarm rate, and its thresholds checked on Gurugram's own floods | Only news-matched reports (floods, never dry cases), so no false-alarm rate |
| **D3** | **Rain gauge readings**: station, time, mm (hourly if kept, else daily), live and back to 2018 | The district administration publishes station totals after storms (e.g. Wazirabad 85 mm, Kadipur 80 mm, Harsaru 80 mm on 1 Sep 2025, [Republic](https://www.republicworld.com/amp/india/gurugram-rain-video-shows-submerged-roads-of-patel-nagar)); IMD runs automatic weather stations | Measured rain for the past 7 days instead of the weather models' own recent runs, and a check on the cloudbursts forecasts miss | Forecast-model rain; IMD's daily gauge grid only in the replay's weather panels |
| **D4** | **Drain network and condition**: storm and master drain alignments, capacity, desilting dates | Master drains at Narsinghpur, Khandsa Chowk (Hero Honda Chowk to Sector-10 depot), Sector 38, Sectors 17/18; 544 km desilted (Centre in the Lok Sabha, [Tribune, 8 Aug 2025](https://www.tribuneindia.com/news/haryana/natural-gradient-between-aravallis-najafgarh-drain-behind-ggram-flooding-centre-in-ls)) | Drain capacity and condition in each spot's vulnerability (a new, documented engine version, not a silent change) | MCG's recorded cause at each spot (silted or blocked drain, no drain) |
| **D5** | **Pump and equipment register**: id, type, capacity, base, status | 141 heavy-duty pumps and 77 suction tankers (Lok Sabha reply, as above); pumps, super-suckers and tankers on standby ([Tribune, 31 Jul 2026](https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/)) | Orders name a specific pump ("send pump P-07 from Sector 10 depot") and flag shortfalls when Severe spots outnumber free pumps | Orders say "pre-position a pump here"; the officer chooses which |
| **D6** | **Zones and duty roster**: 8 zone boundaries; officer per hotspot (EE → AE → JE → sanitation staff) | 8 zones in 2 clusters ([Tribune, 16 Jun 2026](https://www.tribuneindia.com/news/delhi/mcg-expands-cluster-zone-system-to-boost-civic-services-in-gurugram/)); a named chain of responsibility for each point ([Tribune, 31 Jul 2026](https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/)) | Orders per zone, sent to the responsible engineer | Zones from MCG's list; officers copy and send |
| **D7** | **Citizen complaints**: time, location, category (waterlogging) | Staff told to respond to citizen complaints through the control room (same article) | Live confirmation, with exact times | Residents' reports on the Community page; officers use the Field check form |

**Privacy:** D6 contact details stay on the server and are never published; Agrim's API never returns phone numbers.
D7 needs only time, place and category, not the complainant's identity.

---

## 3. Proposed: doesn't exist yet (optional)

| # | Proposal | Why | Agrim without it |
|---|---|---|---|
| P1 | Proposed sensor network: 25 rain gauges, 43 drain-level sensors, 8 underpass monitors (illustrative sites from `pipeline/propose_sensors.py`; spec, upkeep and cost in docs/SENSORS.md) | Measured rain for the cloudburst days the forecasts miss; live proof that water is rising | Works fully; nothing depends on them |

---

## 4. Assumptions

| # | Assumption | Basis | If it's wrong |
|---|---|---|---|
| A1 | Forecast-model rain shows when and roughly where it rains, but misplaces or under-reads short cloudbursts | Global models run on grids of about 10–25 km | D3 gauges; the live outlook says it is experimental |
| A2 | The engine's thresholds, weights and warning matrix are used as built | Set on 2023–25 monsoon data; not yet checked against a full record of real flooding | D2 shows it; any change would be a new, documented engine version |
| A3 | Each spot gets the rain of its weather cell (about 10 km across); within a cell, spots differ only by vulnerability | How the engine maps spots to rain cells (`flood_ml_engine/data/mappings/`) | D3 gauges give local rain |
| A4 | Vulnerability ranks MCG's spots against each other; a low score means less prone than the others, not safe | The engine's static vulnerability (docs/MODEL.md) | D2 and D4 test it |
| A5 | MCG's printed coordinates are used where they could be checked; spots that couldn't are shown grey, not rated | docs/ENGINE_MAPPING_AUDIT.md | D1 supplies checked locations |
| A6 | SOP timings: orders at T-24 h, inlets and pumps by T-12 h, pumps running at Severe spots by T-3 h, field reports by T+24 h | Project brief | Edit `api/orders.py` |
| A7 | MCG has pumps and crews to act on Moderate, High and Severe orders | 141 pumps, 77 tankers (Lok Sabha reply) | D5 makes shortfalls visible |
| A8 | Officers report what happened after storms; that is where the missing ground truth would come from | The desk's Field check form; MCG already files field reports | The engine stays unchecked for longer |
| A9 | The storm replay uses rain recorded afterwards: always labelled a replay, never a forecast | The simulator banner and every card say so | n/a |
| A10 | Zones follow MCG's 8-zone structure (2026) | Tribune, 16 Jun and 31 Jul 2026 | D6 supplies boundaries |

---

## 5. What improves as data arrives

1. **Today (public only):** one risk engine for the live outlook (experimental) and the storm replay; the map,
   hotspot cards, trip checks, Agrim Sathi, citizen alerts and the MCG desk with orders, checklist and field reports.
2. **+ D1, D6:** all 155 spots rated; orders to the right zone and engineer.
3. **+ D2:** the first real check of the engine: how often a warning was right, and a false-alarm rate.
4. **+ D3:** measured rain for the days before a storm, and a check on missed cloudbursts.
5. **+ D4, D5:** drain condition in vulnerability; pump-specific orders.
6. **+ P1 (optional):** live confirmation from sensors.

---

## 6. Draft data request to MCG

> **To:** Commissioner, Municipal Corporation of Gurugram (copy: CEO, GMDA)
> **Subject:** Request for monsoon waterlogging data for a flood early-warning prototype (SustainX 2026)
>
> We are building Agrim, an open early-warning tool that rates MCG's listed waterlogging spots for the next
> 48 hours with a flood-risk engine and turns the levels into SOP orders for zone teams. It runs today on public
> data. To check its warnings against what actually happened, and to rate every spot, we request, in any
> convenient format (spreadsheet or GIS file):
>
> 1. Checked locations for the listed waterlogging spots, with zone and cause.
> 2. Post-storm waterlogging records for 2018–2026: date, location, depth and duration, including watched points
>    that stayed clear.
> 3. Rain gauge readings for Gurugram stations, 2018–2026 (hourly if available).
> 4. Storm-drain alignments and desilting dates.
> 5. The pump and equipment register.
> 6. Zone boundaries.
>
> We will use the data only for this project, credit MCG/GMDA as the source, keep personal details (officer phone
> numbers, complainants) off any public page, and share the results and code with MCG.
>
> — Varun Tuteja, Team Agrim
