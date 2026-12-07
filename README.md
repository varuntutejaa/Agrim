<div align="center">

# Agrim

### Waterlogging early warning for Gurugram

**Rain forecasts say how much rain is coming. Agrim says which of MCG's waterlogging spots are at risk in the next 48 hours, why, and what residents and crews should do.**

[![CI](https://github.com/varuntutejaa/Agrim/actions/workflows/ci.yml/badge.svg)](https://github.com/varuntutejaa/Agrim/actions/workflows/ci.yml)
[![Live app](https://img.shields.io/badge/live-agrim--two.vercel.app-17191e?style=flat-square)](https://agrim-two.vercel.app)
[![API docs](https://img.shields.io/badge/API-OpenAPI_docs-24527a?style=flat-square)](https://agrim-api.onrender.com/docs)
[![Status](https://img.shields.io/badge/status-pilot-c27a0e?style=flat-square)](#limits)
[![SustainX 2026](https://img.shields.io/badge/SustainX-2026-3f7a50?style=flat-square)](#)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232a?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![MapLibre](https://img.shields.io/badge/MapLibre_GL-396CB2?style=flat-square&logo=maplibre&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Neon_Postgres-4169E1?style=flat-square&logo=postgresql&logoColor=white)

[**Open the live app**](https://agrim-two.vercel.app) · [How risk is worked out](docs/MODEL.md) · [API reference](#api-reference) · [Demo script](docs/DEMO_SCRIPT.md)

</div>

> Agrim is a pilot built for SustainX 2026. It is not an official MCG or Government of India service. Its live risk
> levels are experimental: they have not yet been validated against enough observed flooding.

---

## Contents

- [What it does](#what-it-does)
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

The Municipal Corporation of Gurugram (MCG) publishes a monsoon list of waterlogging spots and watches them round the
clock. Agrim rates each of those spots for the **next 24 hours** and the **24 hours after**, with one flood-risk engine,
and uses that rating everywhere:

| Part | What it shows |
|---|---|
| **Home** | How many spots are at each level, the most serious ones, with expected rain and the time of highest risk |
| **Map** | MCG's 157 map points coloured by level, with Next 24 h and 24–48 h buttons, place search, live weather and residents' reports |
| **Hotspot card** | Risk level, expected rain, peak time, the reasons in plain words, travel advice; formulas and model details folded away |
| **Trip check** | Up to three road routes, the spots on each and its travel time; the safer one recommended |
| **Agrim Sathi** | A chat assistant (English and Hindi) that answers from the engine's result, e.g. "Subhash Chowk tomorrow?" |
| **MCG desk** | Spots to manage by level (Severe first) with SOP deadlines, crew SMS and citizen alert text to copy, per-zone order sheet; residents' community reports to verify or leave |
| **Field and community reports** | Crew reports after the rain (the ground truth the engine still needs) and residents' unverified posts |
| **Simulator** | A **historical storm replay**: the whole site as on 23 Aug 2026, with the engine run on the rain satellites recorded then. Not a forecast |
| **About** | How risk is worked out, data and assumptions, the proposed sensor network, every source |

---

## One risk engine

Every colour, count and warning comes from the **MCG flood-risk engine** (`flood_ml_engine/`). Nothing else on the
site scores risk. Full method: [docs/MODEL.md](docs/MODEL.md).

| Level | Colour | Means |
|---|---|---|
| Low risk | Green | The rain expected doesn't raise the risk at this spot |
| Moderate risk | Yellow | Water on the road is possible in heavy rain |
| High risk | Orange | Waterlogging likely around the peak time: avoid the spot then |
| Severe risk | Red | Severe waterlogging risk: avoid during and after the heavy rain |
| Information unavailable | Grey | No assessment (spot not rated, or no usable forecast). **Never shown as low risk** |

1. **Rain hazard H (0–100)**, hour by hour: `H = 100 × (0.45 intensity + 0.35 accumulation + 0.20 unusual rain) × (0.6 + 0.4 wetness)`.
   "Unusual rain" comes from an Isolation Forest trained on the monsoon hours of 2023–25.
2. **Vulnerability V (0–100)** of each spot: MCG's recorded cause, built-up land, low ground, local hollows, flatness;
   K-Means profiles explain it. Quarters Q1–Q4 are cut at V = 50.345, 59.3 and 70.15.
3. **Warning level** from the engine's matrix of hazard band × vulnerability quarter; the highest level in the window is shown.
4. **Risk R = H × (0.4 + 0.6 × V/100)** orders spots within a level. H, V and R are indices, **not probabilities**.

| Mode | Rain | Model |
|---|---|---|
| **Live** (`GET /engine/live`) | Hourly forecasts from ECMWF IFS, GFS and ICON (Open-Meteo) plus the 7 days before, ECMWF soil moisture, quantile-mapped to the engine's training data | The engine's ERA5 model, each weather model scored separately; the level shown is the one at least two reach |
| **Simulator** (`GET /engine/at`) | NASA GPM IMERG V07 rain as recorded, ERA5-Land soil moisture | The engine's IMERG model; reproduces the engine's stored results exactly ([docs/ENGINE_REPLAY_CHECK.md](docs/ENGINE_REPLAY_CHECK.md)) |

The engine holds 155 MCG spots; 131 have checked coordinates and are rated, 24 are grey. The map shows MCG's list as 157
points (some entries are several points). Replayed on recorded rain, the engine gave an Orange or Red warning on the
documented day for **91.7%** of probable waterlogging cases (11 of 12), against **50.0%** for its earlier ERA5 model:
event alignment on a small, unverified sample, not forecast accuracy.

---

## Architecture

```mermaid
flowchart LR
  OM["Open-Meteo<br/>ECMWF · GFS · ICON"] --> LIVE["api/engine_live.py<br/>live: next 24 h, 24-48 h"]
  GH["GitHub Actions<br/>forecast job, 05:05 / 17:05 IST"] -->|"raw forecast"| DB[("Neon Postgres")]
  DB -->|"when Open-Meteo refuses Render"| LIVE
  ENG["flood_ml_engine/<br/>Isolation Forests, configs,<br/>vulnerability table"] --> LIVE
  ENG --> SIM["api/engine.py<br/>historical storm replay (IMERG)"]
  LIVE --> VIEW["api/engine_view.py<br/>one result shape"]
  SIM --> VIEW
  VIEW --> RISK["api/risk.py"]
  RISK --> R1["routes · Sathi · orders ·<br/>alerts · field reports"]
  VIEW --> WEB["web/src/engine.ts<br/>map · card · home · desk"]
```

- **One shape.** Live and replay answer in the same shape (`api/engine_view.py`), so every page reads them the same way.
- **Grey, never green.** A spot the engine can't rate, a forecast that can't be loaded, or one more than 14 hours old
  shows as *Information unavailable* on the server and again in the browser (`web/src/engine.ts`).
- **No stored live forecast.** The web app keeps a stored copy only of the simulator's replay (`web/public/snapshot/`).

---

## Getting started

Python **3.11** and Node **20+**; optionally a Postgres (Neon) connection string for the MCG desk.

```bash
git clone https://github.com/varuntutejaa/Agrim.git && cd Agrim

# API
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-pipeline.txt       # API only: requirements.txt
cp .env.example .env                            # optional: DATABASE_URL, AUTH_SECRET, GROQ_API_KEY
FIELD_REPORTS_DB=sqlite:data/field/dev.sqlite uvicorn api.main:app --reload --port 8000

# Web (second terminal)
cd web && npm install && cp .env.example .env.local
npm run dev                                     # http://localhost:5173
```

The engine's models, settings and stored results are committed in `flood_ml_engine/`; nothing needs training. The
first `GET /engine/live` fetches the forecast by itself.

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
| `DATABASE_URL` | API, GitHub secret | Neon Postgres: desk checklist, alert log, the saved live forecast |
| `AUTH_SECRET` | API | Signs staff sessions; without it nobody can sign in to the desk or send field reports |
| `SCHEDULER` | API | `on` refreshes the live engine every hour at :05 IST |
| `CORS_ORIGINS` | API | Extra allowed web origins |
| `GROQ_API_KEY`, `SATHI_MODEL` | API | Agrim Sathi (server side only) |
| `ALERT_CHANNEL`, `ALERT_TEST_NUMBERS`, `TWILIO_*` | API | `console` (log only, default) or `twilio`, which may text only the listed test numbers |
| `FIELD_REPORTS_DB` | API | Unset: Postgres. `sqlite:data/field/dev.sqlite` for local development |
| `FIELD_RAIN_MMH`, `FIELD_RAIN_WINDOW_H` | API | Rain trigger for the field form, from the live engine's forecast |
| `SATHI_PER_IP`, `ROUTES_PER_IP`, `COMMUNITY_PER_HOUR`, `WEATHER_PER_IP` | API | Rate limits |
| `MCG_CONTACT_NAME`, `MCG_CONTACT_PHONE` | API | Preset contact on reports MCG staff post (default MCG Gurugram, 1800-180-1817) |
| `AGRIM_DB_SCHEMA` | Tests | Throwaway schema for database tests |
| `VITE_API_URL` | Web build | API address baked into the web build |

---

## API reference

Interactive docs: **[agrim-api.onrender.com/docs](https://agrim-api.onrender.com/docs)**.

| Group | Method and path | What it does |
|---|---|---|
| Risk | `GET /engine/live` | The engine on the latest forecast: both windows, every spot, levels, reasons, rain, details |
| | `GET /engine/at?date=YYYY-MM-DD` | Historical storm replay of that day (the simulator) |
| | `GET /engine/hotspots` · `GET /engine/health` | Static vulnerability per spot · engine files loaded? |
| Trips | `GET /routes/check?from=&to=&window=` | Routes with the spots the engine rates Moderate or worse on each |
| Sathi | `POST /sathi/chat` · `GET /sathi/status` | Answers from the engine's result, place search and routes |
| MCG desk | `GET /orders/{zone}?window=&sim_date=` | Order sheet and crew SMS from the engine's levels and actions (`sim_date`: a drill) |
| | `GET /checklist` · `POST /checklist` · `POST /exercise/reset` | SOP ticks (sign-in needed to write) |
| Alerts | `GET /alerts/public` · `POST /alerts/draft` · `POST /alerts/send` · `GET /alerts/log` | High and Severe spots in plain words; SMS and mock IVR for Severe spots; officer-approved sending; the log |
| Weather | `GET /weather/point` · `GET /rain/imd?date=` | Weather at a place · IMD gauge rain for the replay's weather panels (not used for risk) |
| Field | `POST /field-reports` · `GET /field-reports` · `POST /field-reports/{id}/review` · `GET /field/...` | Crew reports, review, places, rain trigger |
| Community | `GET/POST /community/posts` · moderation | Residents' reports (unverified) |
| Staff | `POST /auth/login` · `GET /auth/me` · `GET /auth/roles` | Sign-in for MCG staff |
| Other | `GET /health` · `GET /sensors/proposed` · `GET /network/streams` · `GET /network/drains` | Status · proposed sensor sites (illustrative) · drainage geography |

```bash
API=https://agrim-api.onrender.com
curl -s "$API/engine/live" | jq '.windows.next_24h.counts'
curl -s "$API/engine/at?date=2026-08-23" | jq '.windows.day_2.counts'
```

---

## Data and honesty

- **Nothing shown as real is made up.** Spots without an assessment are grey, never green. The replay is labelled a
  historical storm replay on recorded rain, never a forecast. Desk drills are marked **EXERCISE / अभ्यास**.
- **No probabilities.** Levels, hazard, vulnerability and risk are relative severity. Agreement between weather models
  is not presented as confidence.
- **The engine is used as built.** Its models, thresholds and feature engineering are not retrained or adjusted here.
- **Every source is cited** in [docs/SOURCES.md](docs/SOURCES.md) and on the site's Sources page.
- **What MCG's own data would add**, with evidence it exists: [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md).

---

## Deployment

| Component | Where | How to release |
|---|---|---|
| API | Render web service `agrim-api` (`render.yaml`) | Deploy the API first |
| Web | Vercel project `agrim` → [agrim-two.vercel.app](https://agrim-two.vercel.app) | `python scripts/web_snapshot.py` against an API running the same code, then `cd web && vercel deploy --prod --build-env VITE_API_URL=https://agrim-api.onrender.com` |
| Database | Neon Postgres | Tables created on first use |
| Forecast copy | GitHub Actions `forecast.yml`, 05:05 and 17:05 IST: `python -m api.engine_live push` | Needs the `DATABASE_URL` repository secret |
| Keep-awake | `keep-awake.yml` pings `/health` and `/engine/live` in the daytime | Stops itself after 9 Dec 2026 |

---

## Operations runbook

| Symptom | Cause | Fix |
|---|---|---|
| "Connecting to the live server" | The free Render instance was asleep | Wait up to a minute; open `/health` before a demo |
| Every spot grey, "Risk unavailable" | No forecast newer than 14 h: Open-Meteo refused the server and the saved copy is old | Run the **Forecast** workflow (or check its `DATABASE_URL` secret) |
| Desk says actions are off | `DATABASE_URL` or `AUTH_SECRET` missing on the server | Add them in Render → agrim-api → Environment |
| Sathi says it isn't switched on | `GROQ_API_KEY` missing | Add it on the server |
| Browser blocks API calls | Site address not allowed (CORS) | Add it to `CORS_ORIGINS` |

---

## Testing

```bash
FIELD_REPORTS_DB=sqlite:/tmp/agrim-test.sqlite python -m pytest -q tests
cd web && npm test && npm run build
```

- The engine: the replay reproduces the engine's stored results, the windows, unrated spots grey, the risk formula,
  the past-storm figures on the site, the live forecast (calibration, consensus, missing hours never green, the
  scheduled job's copy, too-old forecasts grey).
- Everything that reads it: routes, Sathi (place and time questions), orders, alerts, field reports, and a check that
  no other risk source or stored live forecast exists.
- Web: the 14-hour guard, map-point counts, labels matching the engine, rain wording.
- Database tests run in a throwaway schema and are skipped without `DATABASE_URL`. CI runs both suites on every push.

---

## Security and privacy

- **No secrets in the repo.** `.env` is gitignored; secrets are set per host.
- **Alerts are safe by default.** The console channel only writes a log; Twilio may text only `ALERT_TEST_NUMBERS`.
  Every send needs a signed-in officer and is logged with masked numbers; the server writes the text itself.
- **No impersonation.** Messages say "Agrim pilot" and never claim to come from MCG.
- **Minimal personal data.** No reporter names or phone numbers in field reports; residents' phone numbers are never
  shown; photos are re-encoded without their hidden location data.

---

## Repository layout

```text
Agrim/
├── flood_ml_engine/      the MCG flood-risk engine: models, configs, vulnerability, stored results, method docs
├── api/
│   ├── engine.py         historical storm replay (IMERG) and the engine's hotspots
│   ├── engine_live.py    the engine on live forecasts; the saved copy
│   ├── engine_view.py    the one result shape: levels, labels, advice, reasons
│   ├── risk.py           how every other part reads the engine
│   ├── routes.py · sathi.py · orders.py · alerts.py · field.py · community.py · weather.py
│   └── main.py · auth.py · db.py · ops.py · notify.py · scheduler.py
├── web/src/
│   ├── engine.ts         the engine in the browser: types, colours, labels, the 14-hour guard
│   ├── live/             map, hotspot card, place panel, trip check, Sathi
│   └── components/       home, MCG desk (ops/), About (about/), field, community
├── pipeline/             data scripts: MCG points, GPS fixes, IMD rain, OpenStreetMap, terrain, proposed sensors
├── scripts/              engine checks, calibration, the web snapshot
├── data/                 MCG list, field places, geography, calibration, IMD rain, templates
├── docs/                 method, data requirements, SOP, sources, design, demo
└── tests/
```

---

## Limits

- **Not yet validated.** There is no record of which spots flooded and which stayed dry, so the levels can't be called
  right or wrong yet; MCG's post-storm records and Agrim's field reports are how that record starts.
- **Forecast rain** misplaces and under-reads short cloudbursts; the engine was trained on reanalysis and satellite rain.
- **Coarse rain grid** (cells about 10 km across): nearby spots get the same rain and differ only by vulnerability.
- **24 spots unrated** until their coordinates are checked, including the one with a verified flooding history.
- **Drain condition on the day** is not an input.

---

## Documentation

| Document | What's in it |
|---|---|
| [docs/MODEL.md](docs/MODEL.md) | How risk is worked out: the engine, live and replay, evaluation, limits |
| [docs/ENGINE_REPLAY_CHECK.md](docs/ENGINE_REPLAY_CHECK.md) | The replay against the engine's own stored results |
| [docs/ENGINE_LIVE_CALIBRATION.md](docs/ENGINE_LIVE_CALIBRATION.md) | Mapping forecast rain and soil moisture onto the engine's training data |
| [docs/ENGINE_MAPPING_AUDIT.md](docs/ENGINE_MAPPING_AUDIT.md) | MCG's 157 map points against the engine's 155 hotspots |
| [docs/DATA_REQUIREMENTS.md](docs/DATA_REQUIREMENTS.md) | Assumptions, MCG data requests with evidence |
| [docs/SOP.md](docs/SOP.md) | How the MCG desk follows the monsoon SOP |
| [docs/SOURCES.md](docs/SOURCES.md) | Every data source and licence |
| [docs/SENSORS.md](docs/SENSORS.md) | The proposed sensor network |
| [docs/NETWORK.md](docs/NETWORK.md) | Drainage geography |
| [docs/DESIGN.md](docs/DESIGN.md) | Design tokens, typography, language |
| [docs/HINDI_REVIEW.md](docs/HINDI_REVIEW.md) | Hindi lines for a native speaker to review |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | The demo, beat by beat |

---

## Author

**Varun Tuteja**: design, data pipeline, the MCG flood-risk engine, API, web app and deployment.
GitHub: [varuntutejaa](https://github.com/varuntutejaa)

### Data credits

Rain: [Open-Meteo](https://open-meteo.com) (ECMWF IFS, NOAA GFS, DWD ICON; CC BY 4.0) · NASA GPM IMERG V07 · ERA5-Land
(© Copernicus Climate Change Service) · IMD gridded rainfall · Terrain: SRTM (NASA/USGS), Copernicus DEM GLO-30 (© DLR /
Airbus, provided under COPERNICUS by the EU and ESA) · Land cover: ESA WorldCover 2021 (CC BY 4.0) · Drains, roads and
place search: © OpenStreetMap contributors (ODbL) · Basemap: OpenFreeMap / OpenMapTiles, satellite imagery © Esri, Maxar,
Earthstar Geographics · Waterlogging points: MCG public notice.

### License

No open-source licence has been chosen yet. Until one is added, all rights are reserved by the author.

<div align="center">
<sub>Agrim · SustainX 2026 · Gurugram</sub>
</div>
