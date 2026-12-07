<div align="center">

# Agrim

### Waterlogging early warning for Gurugram

**Agrim estimates waterlogging severity at Gurugram's municipal hotspots over the next 48 hours and helps MCG staff record what they find on the ground.**

[![CI](https://github.com/varuntutejaa/Agrim/actions/workflows/ci.yml/badge.svg)](https://github.com/varuntutejaa/Agrim/actions/workflows/ci.yml)
[![Live app](https://img.shields.io/badge/live-agrim--two.vercel.app-17191e?style=flat-square)](https://agrim-two.vercel.app)
[![API docs](https://img.shields.io/badge/API-OpenAPI_docs-24527a?style=flat-square)](https://agrim-api.onrender.com/docs)
[![Status](https://img.shields.io/badge/status-pilot-c27a0e?style=flat-square)](#limits)
![SustainX 2026](https://img.shields.io/badge/SustainX-2026-3f7a50?style=flat-square)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232a?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![MapLibre](https://img.shields.io/badge/MapLibre_GL-396CB2?style=flat-square&logo=maplibre&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Neon_Postgres-4169E1?style=flat-square&logo=postgresql&logoColor=white)

[**Open the live app**](https://agrim-two.vercel.app) · [Run locally](#getting-started) · [Field Data Collection](#field-data-collection) · [Model](docs/MODEL.md) · [API reference](#api-reference)

</div>

> Agrim is an independent pilot built for SustainX 2026. Operational forecast validation requires more verified observations of both flooded and dry locations.

---

## Contents

- [What it does](#what-it-does)
- [Field Data Collection](#field-data-collection)
- [One risk engine](#one-risk-engine)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Data and honesty](#data-and-honesty)
- [Deployment](#deployment)
- [Operations runbook](#operations-runbook)
- [Testing](#testing)
- [Security and privacy](#security-and-privacy)
- [Repository layout](#repository-layout)
- [Limits](#limits)
- [Documentation](#documentation)
- [Author](#author)

---

## What it does

Agrim uses the Municipal Corporation of Gurugram (MCG) monsoon hotspot list and one risk engine for the **next 24 hours** and **24–48 hours**.

| Part | What it shows |
|---|---|
| **Home** | Gurugram's current outlook, expected rain, and quick access to the map and route planner |
| **Map** | Satellite imagery by default, 157 municipal pins, two forecast windows, place search, weather and recent reports |
| **Spot details** | Tap the information button on a municipal pin to inspect its terrain, drainage, source weather, hourly scores and severity rules. Download the evidence as JSON. |
| **Route planner** | Search for a start and destination or set exact map pins. Compare up to three routes using flagged hotspots, recent reports and estimated driving times without live traffic. |
| **Agrim Sathi** | A chat assistant (English and Hindi) that answers from the engine's result, e.g. "Subhash Chowk tomorrow?" |
| **MCG Desk** | Zone orders, SOP deadlines, checklists, alert drafts, and field and community report review for authorized roles |
| **Field Data Collection** | Verified physical inspections, a daily register, Excel and CSV exchange, and a labelled dataset export |
| **Field and community reports** | Crew flood reports can be reviewed by staff. Residents can publish photo reports, and staff can verify them or post under MCG's configured identity. |
| **Storm replay** | Historical risk calculated from satellite rain recorded during the 23 August 2026 storm. |
| **About** | Model methodology, data and assumptions, sources, and the proposed sensor network |

## Field Data Collection

**Field Data Collection** sits beside **MCG Desk** for authenticated officers and admins. The sign-in page also offers **Open demo Field Data Collection**, which opens a private practice workspace with the same workflow. Every demo sign-in has its own records, photos, audit history and exports.

1. Search the **155 hotspot records** by name, ID, ward or zone, select a map pin, or use GPS to suggest the nearest verified hotspot.
2. Confirm the hotspot and enter the inspection time in IST. Agrim looks up terrain, drainage, weather and available archived forecasts for that location and hour. Model scores and warning levels appear after the observation is saved.
3. Record Flooded, Not flooded, or Not inspected. Positive and negative labels require physical verification. Depth, road access, drainage, pumping, remarks and photos can be recorded when available. Each edit adds a revision to the audit trail.
4. Use the **Daily Register** to filter by date, ward, zone and inspection status. Repeat visits remain separate. Download a prefilled Excel or CSV sheet for offline entry and upload the completed file for validation.
5. Use **Model readiness** to review verification and coverage, then export one row per inspection. Verified flooded is `1`, verified not flooded is `0`, and missed inspections have a blank target. The export identifies advance predictions, retrospective weather and intervention records. The existing engine remains in use.

The archive retains Agrim's forecast retrieval time and hourly valid times. Upstream initialization times are unavailable from the existing feed. IMD gauges provide daily totals. The scheduled IMERG backfill requires an Earth Engine service account. [Data coverage and setup](docs/FIELD_COLLECTION.md)

---

## One risk engine

Agrim's severity levels come from the **MCG flood-risk engine** in `flood_ml_engine/`. [Model methodology](docs/MODEL.md)

| Level | Colour | Means |
|---|---|---|
| Low risk | Green | The rain expected doesn't raise the risk at this spot |
| Moderate risk | Yellow | Water on the road is possible in heavy rain |
| High risk | Orange | Waterlogging likely around the peak time: avoid the spot then |
| Severe risk | Red | Severe waterlogging risk: avoid during and after the heavy rain |
| Information unavailable | Grey | The spot could not be assessed |

1. Hourly **rain hazard H (0–100)** is `100 × (0.45 intensity + 0.35 accumulation + 0.20 unusual rain) × (0.6 + 0.4 wetness)`. The unusual-rain component uses an Isolation Forest trained on the 2023–25 monsoons.
2. **Vulnerability V (0–100)** combines documented causes, built-up land, low ground, local hollows and flatness. K-means profiles describe the hotspots. Quarters Q1–Q4 are cut at V = 50.345, 59.3 and 70.15.
3. **Warning level** comes from a matrix of hazard bands and vulnerability quarters. Agrim takes each weather model's highest hourly warning within the window.
4. **Risk R = H × (0.4 + 0.6 × V/100)** orders spots within a level. H, V and R are severity indices.

| Mode | Rain | Model |
|---|---|---|
| **Live** (`GET /engine/live`) | Hourly forecasts from ECMWF IFS, GFS and ICON (Open-Meteo) plus the 7 days before, with ECMWF soil moisture and calibration against the engine's training data | The ERA5 model scores each forecast separately. Agrim shows the highest level reached by a majority of the available forecasts. |
| **Simulator** (`GET /engine/at`) | Recorded NASA GPM IMERG V07 rainfall and ERA5-Land soil moisture | The IMERG model reproduces the stored historical results. [Replay checks](docs/ENGINE_REPLAY_CHECK.md) |

The engine holds 155 hotspot records, with 131 eligible for assessment and 24 with missing or unverified coordinates. Some municipal entries have multiple pins, so the public map has 157 points. On a small retrospective sample of 12 probable waterlogging events, the IMERG replay reached Orange or Red on 11 documented days and the earlier ERA5 model reached those levels on six. The events were identified from news reports and await field verification. [Evaluation and caveats](docs/MODEL.md)

---

## Architecture

```mermaid
flowchart LR
  OM["Open-Meteo<br/>ECMWF · GFS · ICON"] --> LIVE["api/engine_live.py<br/>live: next 24 h, 24-48 h"]
  GH["GitHub Actions<br/>Forecast at 05:05 / 17:05 IST<br/>daily weather backfill"] -->|"latest inputs and hourly archives"| DB[("Neon Postgres")]
  DB -->|"forecast fallback"| LIVE
  ENG["flood_ml_engine/<br/>Isolation Forests, configs,<br/>vulnerability table"] --> LIVE
  ENG --> SIM["api/engine.py<br/>historical storm replay (IMERG)"]
  LIVE --> VIEW["api/engine_view.py<br/>one result shape"]
  SIM --> VIEW
  VIEW --> RISK["api/risk.py"]
  RISK --> R1["routes · Sathi · orders ·<br/>alerts · field reports"]
  VIEW --> WEB["web/src/engine.ts<br/>map · card · home · desk"]
  LIVE --> EVIDENCE["Spot details"]
  SIM --> EVIDENCE
  DB <-->|"inspections, revisions, photos and weather evidence"| FIELD["api/collection.py"]
  FIELD <--> STAFF["web/src/collection/<br/>official and demo workspaces"]
```

- The live and replay endpoints share the response shape in `api/engine_view.py`.
- The API and browser show *Information unavailable* for unassessed spots and when the forecast is missing or more than 14 hours old.
- The browser bundles a snapshot of the fixed storm replay. Postgres stores the latest forecast for server fallback and the hourly forecast archive for field inspections.

---

## Getting started

Use Python **3.11** and Node.js **22**, the versions used by CI. SQLite supports local staff and demo workflows. Hosted operations and forecast archives use Postgres.

```bash
git clone https://github.com/varuntutejaa/Agrim.git
cd Agrim

# API
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(48))'
# Paste the generated value into AUTH_SECRET in .env to enable staff and demo sign-in.
FIELD_REPORTS_DB=sqlite:data/field/dev.sqlite python -m uvicorn api.main:app --reload --port 8000

# Web (second terminal)
cd web
npm ci
cp .env.example .env.local
npm run dev
```

Open [localhost:5173](http://localhost:5173). For the inspection workflow, open [MCG sign in](http://localhost:5173/#/login) and click **Open demo Field Data Collection**. To create a local officer account, run `FIELD_REPORTS_DB=sqlite:data/field/dev.sqlite python -m api.auth create-user local-officer --role officer` from the repository root and set a password at the prompt.

The models, settings and historical data ship in `flood_ml_engine/`. The first `GET /engine/live` loads the forecast on demand. Install `requirements-pipeline.txt` for the test suite and data-processing scripts.

<details>
<summary><b>Engine checks and data scripts</b></summary>

```bash
python scripts/engine_replay_check.py          # the replay against the engine's stored results
python scripts/engine_mapping_audit.py         # MCG map points against the engine's hotspots
python scripts/engine_metrics.py               # past-storm figures shown on the site
python scripts/engine_method_json.py           # engine settings shown on "How risk is worked out"
python scripts/engine_live_calibration.py      # forecast-to-ERA5 quantile maps (needs network)
python -m pipeline.imd_rain                    # IMD gauge rain for the replay's weather panels (needs imdlib)
python -m pipeline.mcg_points                  # MCG's map points from data/mcg_hotspots.csv
```

</details>

---

## Configuration

Secrets live in `.env` (gitignored) locally and in each host's settings in production. Never commit them.

| Variable | Where | Purpose |
|---|---|---|
| `DATABASE_URL` | API, GitHub Actions secret | Neon Postgres for staff accounts, operations, reports, inspections, audits and weather archives |
| `AUTH_SECRET` | API | A random value of at least 32 characters for signing staff and demo sessions |
| `DEMO_ACCOUNT` | API | The public demo is enabled by default. Set `0` to disable it. |
| `SCHEDULER` | API | `on` refreshes the live engine every hour at :05 IST |
| `CORS_ORIGINS` | API | Extra allowed web origins |
| `GROQ_API_KEY`, `SATHI_MODEL` | API | Agrim Sathi (server side only) |
| `ALERT_CHANNEL`, `ALERT_TEST_NUMBERS`, `TWILIO_*` | API | `console` (log only, default) or `twilio`, which may text only the listed test numbers |
| `FIELD_REPORTS_DB` | API | Uses Postgres by default. Set `sqlite:data/field/dev.sqlite` for local staff, report and inspection storage. |
| `AGRIM_EE_SERVICE_ACCOUNT_JSON` | GitHub Actions secret | Enables scheduled NASA IMERG backfill from Earth Engine |
| `AGRIM_EE_PROJECT` | GitHub Actions variable | Optional Earth Engine project override |
| `FIELD_RAIN_MMH`, `FIELD_RAIN_WINDOW_H` | API | Rain trigger for the field form, from the live engine's forecast |
| `SATHI_PER_IP`, `ROUTES_PER_IP`, `COMMUNITY_PER_HOUR`, `WEATHER_PER_IP` | API | Rate limits |
| `MCG_CONTACT_NAME`, `MCG_CONTACT_PHONE` | API | Preset contact on reports MCG staff post (default MCG Gurugram, 1800-180-1817) |
| `AGRIM_DB_SCHEMA` | Tests | Throwaway schema for database tests |
| `VITE_API_URL` | Web build | API address baked into the web build |

---

## API reference

Browse the interactive API docs. [Local OpenAPI](http://localhost:8000/docs) · [Hosted OpenAPI](https://agrim-api.onrender.com/docs)

| Group | Method and path | What it does |
|---|---|---|
| Risk | `GET /engine/live` | The engine on the latest forecast: both windows, every spot, levels, reasons, rain, details |
| | `GET /engine/at?date=YYYY-MM-DD` | Historical storm replay of that day (the simulator) |
| | `GET /engine/hotspots` · `GET /engine/health` | Static vulnerability per spot · engine files loaded? |
| | `GET /engine/point-details/{point_id}` | Pin-specific severity, weather inputs and hourly evidence. Use `window=next_24h` or `day_2` and optionally `date=YYYY-MM-DD` for replay. |
| Trips | `GET /routes/check?from_lat=&from_lon=&to_lat=&to_lon=&window=` | Routes from exact coordinates, with model flags and recent reports. The endpoint also accepts `from` and `to` place names. |
| Sathi | `POST /sathi/chat` · `GET /sathi/status` | Answers from the engine's result, place search and routes |
| MCG desk | `GET /orders/{zone}?window=&sim_date=` | Order sheet and crew SMS from the engine's levels and actions (`sim_date`: a drill) |
| | `GET /checklist` · `POST /checklist` · `POST /exercise/reset` | SOP ticks (sign-in needed to write) |
| Alerts | `GET /alerts/public` · `POST /alerts/draft` · `POST /alerts/send` · `GET /alerts/log` | High and Severe spots in plain words; SMS and mock IVR for Severe spots; officer-approved sending; the log |
| Weather | `GET /weather/point` · `GET /rain/imd?date=` | Weather at a place · IMD gauge rain for the replay's weather panels (not used for risk) |
| Field reports | `POST /field-reports` · `GET /field-reports` · `POST /field-reports/{id}/review` · `GET /field/rain-status` | Crew submissions, staff review and the rain trigger |
| Field Data Collection | `GET /field-collection/hotspots` · `GET /field-collection/evidence/{hotspot_id}?observed_at=` | Municipal records and weather evidence. Observation times include a timezone offset. |
| | `POST /field-collection/observations` · `PUT /field-collection/observations/{id}?version=` | Save an inspection or add a versioned edit. An observation also has `/evidence` and `/audit` endpoints. |
| | `GET /field-collection/photos/{id}` | Retrieve a photo from the current inspection workspace |
| | `GET /field-collection/register?day=` · `GET /field-collection/readiness` | The daily register and coverage for future training |
| | `GET /field-collection/sheet?day=&format=` · `POST /field-collection/sheet?format=` · `GET /field-collection/training` | Download Excel or CSV, upload a completed sheet as the request body, and export labelled inspections |
| Community | `GET /community/posts` · `POST /community/posts` · `POST /community/posts/{post_id}/{action}` | Resident submissions, MCG staff posts and staff moderation |
| Staff | `POST /auth/login` · `GET /auth/me` · `GET /auth/roles` · `GET /auth/demo` | Staff sign-in, permissions and the public demo |
| Other | `GET /health` · `GET /sensors/proposed` · `GET /network/streams` · `GET /network/drains` | Status · proposed sensor sites (illustrative) · drainage geography |

```bash
API=https://agrim-api.onrender.com
curl -fsS "$API/engine/live" | jq '.windows.next_24h.counts'
curl -fsS "$API/engine/at?date=2026-08-23" | jq '.windows.day_2.counts'
curl -fsS "$API/engine/point-details/MCG-001?date=2026-08-23&window=day_2" | jq '.assessment.level'
```

Field Data Collection endpoints require the bearer token returned by staff or demo sign-in. The API assigns the workspace from the signed session.

---

## Data and honesty

- Missing inputs and unknown outcomes remain unavailable. The map uses grey for unassessed spots, and the inspection export leaves unverified outcomes blank.
- Hazard, vulnerability and risk are relative severity indices. The replay uses recorded rainfall. Desk drills are labelled **EXERCISE / अभ्यास**.
- Field collection preserves source and time metadata for gauge, satellite, reanalysis and forecast data. Demo records stay outside the official register and training exports. [Field data sources](docs/FIELD_COLLECTION.md)
- Source credits and MCG data requirements are documented in the repository and on the site's Sources page. [Sources](docs/SOURCES.md) · [Data requirements](docs/DATA_REQUIREMENTS.md)

---

## Deployment

| Component | Where | How to release |
|---|---|---|
| API | Render web service `agrim-api` (`render.yaml`) | Deploy from `main` first and verify `/health`. Configure `DATABASE_URL` and `AUTH_SECRET` for staff workflows. |
| Web | Vercel project `agrim` → [agrim-two.vercel.app](https://agrim-two.vercel.app) | `python scripts/web_snapshot.py` against an API running the same code, then `cd web && vercel deploy --prod --build-env VITE_API_URL=https://agrim-api.onrender.com` |
| Database | Neon Postgres | Tables are created on first use. Demo inspections and official inspections use separate tables. |
| Forecast and archives | GitHub Actions `forecast.yml` at 05:05 and 17:05 IST | Set `DATABASE_URL`. Each successful run saves the latest forecast and archives hourly inputs and scores. The morning run also backfills inspection weather. |
| Satellite backfill | Earth Engine, called from the Forecast workflow | Set `AGRIM_EE_SERVICE_ACCOUNT_JSON` and validate the credentialed IMERG request. [Backfill setup](docs/FIELD_COLLECTION.md#scheduled-collection) |
| Keep-awake | `keep-awake.yml` pings `/health` and `/engine/live` in the daytime | Temporary judging workflow through 9 December 2026 |

---

## Operations runbook

| Symptom | Cause | Fix |
|---|---|---|
| "Connecting to the live server" | The free Render instance was asleep | Wait up to a minute; open `/health` before a demo |
| Every spot grey, "Risk unavailable" | No forecast newer than 14 h: Open-Meteo refused the server and the saved copy is old | Run the **Forecast** workflow (or check its `DATABASE_URL` secret) |
| Desk says actions are off | `DATABASE_URL` or `AUTH_SECRET` missing on the server | Add them in Render → agrim-api → Environment |
| Demo button is missing | Staff storage or signing is unavailable, or the public demo is disabled | Configure `AUTH_SECRET` and staff storage. Check `DEMO_ACCOUNT` and restart the API. |
| Inspection weather says "Awaiting data" | The source hour is missing, awaiting publication, or awaiting backfill | Check the source and time shown in the evidence panel and the **Forecast** workflow logs. [Data availability](docs/FIELD_COLLECTION.md#data-and-availability) |
| Sathi says it isn't switched on | `GROQ_API_KEY` missing | Add it on the server |
| Browser blocks API calls | Site address not allowed (CORS) | Add it to `CORS_ORIGINS` |

---

## Testing

```bash
python -m pip install -r requirements-pipeline.txt
FIELD_REPORTS_DB=sqlite:/tmp/agrim-test.sqlite python -m pytest -q tests
cd web && npm test && npm run build
```

- Engine tests cover historical replay, live consensus, calibration, freshness and the point-level evidence behind severity levels.
- API tests cover routes, Sathi, alerts, staff roles, field and community reports, and Field Data Collection. Collection tests include revisions, atomic Excel and CSV import, timed forecast joins, nullable labels and demo isolation.
- Web tests cover place suggestions, field form logic, risk labels and forecast freshness.
- Database tests run in a throwaway schema and are skipped without `DATABASE_URL`. CI runs both suites on every push.

---

## Security and privacy

- `.env` and host settings hold private credentials. The sign-in page displays the public demo credentials for practice use.
- Official inspections require officer or admin permissions. Demo access is scoped to the signed session, including inspection photos, audits and exports. Official imports reject demo monitoring sheets.
- Alert sends require an authorized officer and are logged with masked recipients. The default console channel logs only, and the Twilio channel is restricted to `ALERT_TEST_NUMBERS`. Messages identify Agrim as a pilot.
- The public community feed omits residents' contact numbers. Photo uploads are re-encoded to remove embedded metadata.

---

## Repository layout

```text
Agrim/
├── flood_ml_engine/      the MCG flood-risk engine: models, configs, vulnerability, stored results, method docs
├── api/
│   ├── engine.py         historical storm replay (IMERG) and the engine's hotspots
│   ├── engine_live.py    the engine on live forecasts; the saved copy
│   ├── engine_view.py    the one result shape: levels, labels, advice, reasons
│   ├── spot_detail.py    terrain, weather and hourly scores behind a map pin
│   ├── collection*.py   inspections, workspaces, photo and audit storage, sheets and weather archives
│   ├── risk.py           how every other part reads the engine
│   ├── routes.py · sathi.py · orders.py · alerts.py · field.py · community.py · weather.py
│   └── main.py · auth.py · db.py · ops.py · notify.py · scheduler.py
├── web/src/
│   ├── engine.ts         the engine in the browser: types, colours, labels, the 14-hour guard
│   ├── live/             satellite map, place search, route planner and spot details
│   ├── collection/       Field Data Collection for officials and demo sessions
│   ├── field/ · community/   crew reports and resident reports
│   └── components/       home, sign-in, MCG Desk, About and Sathi
├── pipeline/             data scripts: MCG points, GPS fixes, IMD rain, OpenStreetMap, terrain, proposed sensors
├── scripts/              engine checks, calibration, the web snapshot
├── data/                 MCG list, field places, geography, calibration, IMD rain, templates
├── docs/                 method, data requirements, SOP, sources, design, demo
└── tests/
```

---

## Limits

- **Operational forecast validation is pending.** Field Data Collection provides a way to build the verified flooded and dry sample needed for independent evaluation.
- **Forecast rain** misplaces and under-reads short cloudbursts; the engine was trained on reanalysis and satellite rain.
- **Coarse rain grid** (cells about 10 km across): nearby spots get the same rain and differ only by vulnerability.
- **24 engine hotspots lack verified coordinates** for assessment.
- **Day-of drainage and interventions** are recorded for future analysis. The live engine uses a static vulnerability score and forecast weather.

---

## Documentation

| Document | What's in it |
|---|---|
| [docs/MODEL.md](docs/MODEL.md) | How risk is worked out: the engine, live and replay, evaluation, limits |
| [docs/ENGINE_REPLAY_CHECK.md](docs/ENGINE_REPLAY_CHECK.md) | The replay against the engine's own stored results |
| [docs/ENGINE_LIVE_CALIBRATION.md](docs/ENGINE_LIVE_CALIBRATION.md) | Mapping forecast rain and soil moisture onto the engine's training data |
| [docs/ENGINE_MAPPING_AUDIT.md](docs/ENGINE_MAPPING_AUDIT.md) | MCG's 157 map points against the engine's 155 hotspots |
| [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md) | Assumptions, MCG data requests with evidence |
| [docs/FIELD_COLLECTION.md](docs/FIELD_COLLECTION.md) | Inspection workflow, demo isolation, weather backfill and labelled exports |
| [docs/SOP.md](docs/SOP.md) | How the MCG desk follows the monsoon SOP |
| [docs/SOURCES.md](docs/SOURCES.md) | Every data source and licence |
| [docs/SENSORS.md](docs/SENSORS.md) | The proposed sensor network |
| [docs/NETWORK.md](docs/NETWORK.md) | Drainage geography |
| [docs/DESIGN.md](docs/DESIGN.md) | Design tokens, typography, language |
| [docs/HINDI_REVIEW.md](docs/HINDI_REVIEW.md) | Hindi lines for a native speaker to review |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | The demo, beat by beat |

---

## Author

**Varun Tuteja** built Agrim's design, data pipeline, flood-risk engine, API and web app. [GitHub profile](https://github.com/varuntutejaa)

### Data credits

Weather sources include Open-Meteo, NASA GPM IMERG, Copernicus ERA5 and ERA5-Land, and IMD gridded rainfall. Terrain and land cover come from SRTM, Copernicus DEM and ESA WorldCover. Geography and search use the MCG hotspot list, OpenStreetMap and Overture Maps. Basemaps use Esri satellite imagery and OpenFreeMap street data. [Full attribution and licences](docs/SOURCES.md)

### License

No open-source licence has been chosen yet. Until one is added, all rights are reserved by the author.

<div align="center">
<sub>Agrim · SustainX 2026 · Gurugram</sub>
</div>
