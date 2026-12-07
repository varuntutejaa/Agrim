# How risk is worked out

Agrim has one source of flood risk: the **MCG flood-risk engine** in `flood_ml_engine/`. Every level, colour, count,
summary and warning on the site comes from it: the map, the hotspot cards, the home page, trip checks, Agrim Sathi, the
MCG desk's orders, citizen alerts and the level stored on field reports. Agrim uses the engine's trained models,
thresholds and feature engineering as they are; it does not retrain or adjust them.

The earlier rule system (rain scored against each hotspot's own record on Agrim's first list of 19 spots, the 75/25
points score, Red/Amber/Green voting across weather models, the untrained XGBoost "Tier B", the backtest and officer
overrides) was removed in December 2026. It is kept in Git history only.

The engine's own write-ups are the full reference: `flood_ml_engine/docs/HAZARD_RISK_METHODOLOGY.md`,
`STATIC_VULNERABILITY_METHODOLOGY.md` and `IMERG_PIPELINE_AND_RESULTS.md`.

## What is rated

| | Count | Shown as |
|---|---|---|
| Spots in the engine (MCG's monsoon list) | 155 | |
| Rated: checked coordinates, so placed on the weather grid | 131 | a level for each window |
| Not rated: coordinates unchecked (22) or missing (2) | 24 | grey, *Information unavailable* |
| Points on the map (some list entries are several points) | 157 | 131 on a rated spot, 26 grey |

`scripts/engine_mapping_audit.py` checks every map point against the engine's hotspots
([ENGINE_MAPPING_AUDIT.md](ENGINE_MAPPING_AUDIT.md)).

## The levels

| Level | Colour | Travel advice (English; Hindi on the site) | MCG action (the engine's `operational_actions`) |
|---|---|---|---|
| Low risk | Green | Travel as usual, but take care in any sudden heavy shower | Routine operations; no rainfall-driven action |
| Moderate risk | Yellow | Allow extra time and don't drive through standing water | Watch: confirm pump and crew availability; check drain inlets; monitor rain updates |
| High risk | Orange | Avoid this spot around the peak time, or take another road | Prepare: pre-position pump and crew; clear inlets; alert Traffic Police; ward JE/AE on call |
| Severe risk | Red | Avoid during and after the heavy rain; never drive or walk through water whose depth you can't see | Respond: pumps running; field team on site; traffic diversion and GMDA trunk-drain status; public advisory |
| Information unavailable | Grey | No assessment: that does not mean the spot is safe | Check the spot as usual |

The wording lives in `api/engine_view.py` (labels, advice, reasons) and `flood_ml_engine/config/risk_engine_config.json`
(actions). The About page's copy is generated from both (`scripts/engine_method_json.py`) and checked by the tests.

## How a spot gets its level

**1. Rain hazard H (0 to 100), every hour.**

`H = 100 × (0.45 × intensity + 0.35 × accumulation + 0.20 × unusual rain) × (0.6 + 0.4 × wetness)`

- *Intensity*: rain in the last 3 hours; *accumulation*: rain in the last 24 hours. Each rises from 0 to 1 between a
  light and a very heavy amount.
- *Unusual rain*: an Isolation Forest trained on the monsoon hours of 2023–25 (rain over 1 h to 7 days, the wettest
  hour, soil moisture) scores how unusual each hour is. Only the most unusual 10% count, and only once rain has fallen.
- *Wetness*: soil moisture (0–7 cm). Dry ground cuts the hazard to 60%.
- Bands: none 0–10, low 10–25, moderate 25–50, high 50–75, severe 75–100.

**2. Vulnerability V (0 to 100) of each spot**, from five components weighted by importance × reliability: MCG's
recorded cause (41%), built-up land within 250 m (26%), low ground (17%), lower than its surroundings (12%), flat ground
(4%). SRTM terrain is weighted down because its error is as large as the signal. V ranks spots within MCG's list; a low
V means less prone than the others, not safe. K-Means clustering groups spots into three profiles that explain the
score. For the 13 rated spots with no recorded cause, V is provisional and the card shows its range.

**3. Warning level**: the hazard band against the vulnerability quarter (Q1–Q4 cut at V = 50.345, 59.3 and 70.15, the
quartiles of the 118 spots whose cause MCG recorded):

| Hazard band | Q1 | Q2 | Q3 | Q4 |
|---|---|---|---|---|
| none | Green | Green | Green | Green |
| low | Green | Green | Green | Yellow |
| moderate | Yellow | Yellow | Orange | Orange |
| high | Orange | Orange | Red | Red |
| severe | Red | Red | Red | Red |

Each window shows the highest level reached in its hours, then the highest risk; the card gives that hour as the peak
and the first hour at Moderate or worse as the onset.

**4. Risk R = H × (0.4 + 0.6 × V/100)** orders spots within a level (home page, desk). It does not set the level.

H, V and R are relative indices, **not probabilities of waterlogging**.

## Live: the next 24 h and 24–48 h

`api/engine_live.py`, `GET /engine/live`.

- **Inputs**: hourly rain from ECMWF IFS, GFS and ICON (Open-Meteo), with the 168 hours before now from the same models'
  recent runs, and ECMWF's 0–7 cm soil moisture, at the engine's 5 ERA5 cells. Open-Meteo's hourly rain is stamped at
  the end of its hour; it is moved to the engine's convention (rain in [H, H+1) at H).
- **Model**: the engine's ERA5 model, the one trained on hourly reanalysis rain. (The IMERG model needs half-hourly
  satellite rain rates, which no forecast gives.)
- **Calibration**: each model's rain and the soil moisture are quantile-mapped to the engine's ERA5 inputs, fitted on
  archived June–September 2023–25 forecasts ([ENGINE_LIVE_CALIBRATION.md](ENGINE_LIVE_CALIBRATION.md)). Input
  calibration only: not a test of waterlogging prediction.
- **Consensus**: each weather model is scored on its own; the level shown is the highest one more than half of them
  reach (with three, the middle one). Every model's level is on the card. Agreement is not a measure of confidence.
- **Windows**: [issue time + 1 h, + 25 h) and [+ 25 h, + 49 h), hourly.
- **Missing data is never low risk.** Nothing is filled in. A model with no usable hour in a window, or rated low risk
  with hours missing, gives no assessment; a spot no model can assess is grey. A forecast that can't be loaded, or is
  more than 14 hours old, turns every spot grey (checked on the server and again in the browser).
- **When Open-Meteo refuses the server**, it scores the raw forecast the scheduled GitHub job saved to the database
  (`.github/workflows/forecast.yml`), if that is fresh enough.
- **Experimental**: the engine was fitted on reanalysis and satellite rain, not on forecasts, and the live levels have
  not been validated against observed flooding. Outside June–September the thresholds still come from monsoon months.

## Simulator: a historical storm replay

`api/engine.py`, `GET /engine/at?date=…`. The simulator shows the whole site as on 23 Aug 2026.

- The engine's IMERG model on NASA GPM IMERG V07 rain **as recorded** (half-hourly; 2026 is the provisional early run),
  with ERA5-Land soil moisture: what the warnings would have been with the rain that actually fell. It is **not a
  forecast anyone had at the time**.
- Windows: 24 h from 08:30 IST on the day, and the 24 h after.
- Agrim's replay reproduces the engine's stored results exactly: every stored hour of hazard, and 63,928
  hotspot-windows with 0 differences in level, risk or peak hour ([ENGINE_REPLAY_CHECK.md](ENGINE_REPLAY_CHECK.md)).
- 23 Aug 2026: the first window is all Low (131) with 24 grey; the 24 h after has 59 High, 55 Moderate, 17 Low, 24 grey.
- The replay's weather panels show IMD's gauge rain for the day (`GET /rain/imd`): weather information only.

## How the engine lined up with past storms

Recomputed from the engine's stored results by `scripts/engine_metrics.py` (shown on the About page from
`web/src/components/about/engineMetrics.json`; the tests check the two agree). These are **historical event-alignment
figures on recorded rain, not forecast accuracy**.

| Figure | IMERG model (used by the replay) | Baseline: the engine's earlier ERA5 model |
|---|---|---|
| Probable waterlogging cases (news-matched, unverified) with an Orange or Red warning on the documented day | **11 of 12 (91.7%)** | 6 of 12 (50.0%) |
| Held-out 2026 storm dates in the top 10% of that monsoon's days by hazard | **6 of 7** | 3 of 7 |
| Documented storm dates (2023–26) reaching high or severe hazard | **12 of 16** | 8 of 16 |

- The engine's write-up gives 58.3% for the baseline; its stored results give 6 of 12 at Orange or Red (7 only if
  Yellow is counted), so 50.0% is shown.
- 9 of the 16 storm dates are from 2023–25, the years the thresholds were fitted on. 2026 set no threshold.
- Days with a warning and no report are unlabelled, so there is no false-alarm rate. Small samples and unverified
  labels: a sign the engine responds to real storms, not a hit rate. The live forecast has not been evaluated this way.

## What it can't do yet

- **No ground truth**: no record of which spots flooded on which days. MCG's post-storm records (D2 in
  [DATA_REQUIREMENTS.md](DATA_REQUIREMENTS.md)) and Agrim's field reports are how it would start.
- **Coarse rain**: cells about 10 km across, so nearby spots get the same rain.
- **Forecast error**: global models misplace and under-read short cloudbursts.
- **24 spots unrated** until their coordinates are checked, including Sheetla Mandir Road, the only spot with a verified
  flooding history.
- **Drain condition on the day** (blocked, desilted, pumps running) is not an input.
