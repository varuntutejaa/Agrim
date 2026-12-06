# Risk model

Two tiers. **Tier A (rules)** runs now and needs no flood records.
**Tier B (XGBoost + SHAP)** comes in milestone 6, once `data/incidents.csv`
has enough sourced flood reports.

Code: `model/rules.py` (the score), `model/climatology.py` (each hotspot's
rain record), `model/run_forecast.py` (scores the live forecast).
Tests: `tests/test_rules.py`.

## Why rain is scored against each hotspot's own record

The forecast models behind Open-Meteo are much smoother than a rain gauge.
In ECMWF's 2018–2026 monsoon record over Gurugram:

- daily rain reached IMD's "heavy" mark (64.5 mm) on only **2 days** out of 1,098;
- the wettest single hour was about **30 mm**;
- 31 Jul 2025, a day with widely reported waterlogging, shows only **25–30 mm**.

Scoring model rain against gauge thresholds would therefore almost never
flag anything. Instead, the forecast is compared with **the same model's own
history at that hotspot**: "wetter than 99% of monsoon hours here".

`model/climatology.py` computes, for each hotspot and every monsoon hour of
2018–2026 (ECMWF IFS), three rolling windows: 24 h total, wettest hour in
24 h, and 72 h total. It saves their percentiles to
`data/model/rain_climatology.csv`.

Rarity is expressed as e = −log10(1 − percentile): 90th percentile → 1,
99th → 2, 99.9th → 3. On the screen it's shown as "about once a monsoon",
"about once in 8 monsoons", and so on (assuming 122 monsoon days a year).

## Tier A: the points score (rules-v1)

These are **starting values chosen by the team, not fitted to past floods.**
They must be recalibrated once incidents.csv has events.

| Part | What | Points | 0 points at | Full points at |
|------|------|-------:|-------------|----------------|
| A | Forecast rain, next 24 h, nearest grid point | 35 | 90th percentile of this spot's record | 99.9th percentile |
| B | Wettest forecast hour | 20 | 90th percentile | 99.9th percentile |
| C | Forecast rain over the upstream area (own catchment + upstream hotspots' catchments) | 10 × min(1, upstream km² ÷ 10) | 90th percentile | 99.9th percentile |
| D | Ground already wet: rain in the last 72 h | 10 | 90th percentile of 72 h totals | 99.9th percentile |
| E1 | Low spot: height vs average of surrounding 1 km | 10 | +1 m | −3 m |
| E2 | Near drain level (height above nearest drainage) | 5 | 5 m | 0.5 m |
| E3 | Built-up share within ~500 m | 5 | 0% | 100% |
| E4 | Land draining towards it (within 150 m, log scale) | 5 | 0.1 km² | 50 km² |
| F | Simulator only: a drain this hotspot's water passes through is marked blocked | 20 | not blocked | blocked |

- **Floods** in a scenario when the score is **≥ 50**. Terrain plus wet
  ground can reach at most 35, so nothing floods without forecast rain.
- The headline score uses **ECMWF**, the same model as the record. GFS and
  ICON are scored the same way (against the same ECMWF record) and each
  casts a vote; see below.

## Confidence and levels

**Live forecast: three weather models vote.** Each window is scored once
with ECMWF IFS, once with NOAA GFS and once with DWD ICON rain. A model
"shows flooding" when its score reaches 50. Every hotspot shows the vote as
three squares ("2 of 3 weather models show flooding").

| Outlook | Rule | Confidence |
|---------|------|------------|
| Likely | all 3 models show flooding | High |
| Possible | 1 or 2 models show flooding | Medium if 2, Low if 1 |
| Unlikely | no model shows flooding | – |

If a model returns no data for a point, the vote is out of the models that
did (e.g. "2 of 2").

**Simulator and replays: rain scenarios.** There is only one rain value
there, so each window is scored three times, with rain × 0.7 (low), × 1.0
(expected) and × 1.4 (high). Past rain isn't scaled, because it has already
fallen.

| Outlook | Rule | Confidence |
|---------|------|------------|
| Likely | floods in expected **and** high | High if it also floods in low, else Medium |
| Possible | floods only in high | Low |
| Unlikely | floods in none | – |

| Level | Rule | Recommended action (SOP) |
|-------|------|--------------------------|
| **Red** | Likely **and** high impact: expected score ≥ 65, or water flows on to another hotspot, or MCG severity grade A / 1 / High | Move a pump here and clear gullies by T-12 h; test the pump at T-3 h |
| **Amber** | Possible, or Likely with lower impact | Clear gullies by T-12 h; keep a pump on standby nearby |
| **Green** | Unlikely | No action |

**Drivers:** the three parts that added the most points, in plain words
(e.g. "Sits 2.4 m below its surroundings").

**Probability:** the score is **not** a probability, and the API and UI say
so. A calibrated probability needs flood records (Tier B).

## Windows and timing

- **Next 24 h** and **Day 2** (24–48 h ahead), from the hour of the run (IST).
- **Wettest hours:** hours with at least half of the peak rate (and ≥ 1 mm),
  used for alert wording like "6–10 PM today".

## Inputs not used yet (kept as empty fields)

- `drain_silt_status`, `drain_level_m`: null until MCG or sensor data exists.
- `history.flood_rate`: past flood rate at the hotspot, shown once it has
  ≥ 3 sourced reports in incidents.csv. It isn't in the score, because Tier A
  must work without labels.

## Check on past days (ECMWF record, all 19 hotspots)

| Day | Model rain (24 h, peak hour) | Red / Amber / Green |
|-----|------------------------------|---------------------|
| 19 Jul 2021 | 90 mm, 11 mm/h | 8 / 11 / 0 |
| 12 Sep 2024 | 73 mm, 14 mm/h | 14 / 5 / 0 |
| 31 Jul 2024 | 67 mm, 23 mm/h | 12 / 7 / 0 |
| 7 Aug 2026 | 52 mm, 10 mm/h | 0 / 13 / 6 |
| 1 Sep 2025 | 39 mm, 10 mm/h | 0 / 8 / 11 |
| 31 Jul 2025 | 30 mm, 6 mm/h | 0 / 1 / 18 |
| 15 Jul 2023 | 12 mm, 2 mm/h | 0 / 0 / 19 |

Hero Honda Chowk scores highest on every day. **31 Jul 2025 is a known
miss.** The model's rain that day is far below what was reported on the
ground, which is the main weakness of model rain for short cloudbursts.
Thresholds should be retuned on sourced flood reports, not on this one
anecdote.

## Scheduling

`api/scheduler.py` (on when `SCHEDULER=on`): fetch and re-score at 05:05 and
17:05 IST. While any hotspot is Red or Amber ("storm mode"), it runs every
hour. Results are precomputed into `data/forecast/latest_risk.json`, so the
map never waits on the weather service.

## Simulator (milestone 4)

`model/simulate.py`, served by `POST /simulate`, runs **the same rules** on
rain the presenter chooses. Results are always labelled **EXERCISE / अभ्यास**
and flagged `is_synthetic: true`.

- **Design a storm:** 24 h rain, heaviest hour and rain in the 3 days
  before, either across the whole city or as a local storm. A local storm's
  rain fades with distance from the centre: × exp(−½ (d / radius)²), so it's
  61% at one radius and 14% at two. Upstream rain is the average of that
  factor over each hotspot's upstream grid points. The heaviest hour is
  capped at the 24 h total.
- **Simulator mode (`GET /forecast/at?date=`, `model/simulate.py as_of`):**
  the whole site on a past day, from **IMD rain-gauge rain**
  (`data/model/imd_rain.json`, see SOURCES.md). Next 24 h = the 24 h from
  08:30 IST that day (IMD rain day D+1); day 2 = the 24 h after (D+2); rain in
  the 3 days before = rain days D−2..D. Each hotspot takes the IMD cell it lies
  in (all 19 fall in the 28.5 N, 77.0 E cell). Gauges give daily totals only, so
  there is no heaviest hour: its 20 points go to the day's total (55 for the
  day), and rarity is judged against IMD's own 2018–2025 monsoon percentiles
  for that cell, not the ECMWF record (IMD wet days are about twice ECMWF's).
  The Tier B model is not applied (it was trained on ECMWF rain).
  `GET /rain/imd?date=` gives the cells for the map and weather panels.
- **MCG flood-risk engine (`flood_ml_engine/`, `api/engine.py`):** a second,
  independent model for MCG's 155 listed hotspots (131 with verified coordinates).
  Hazard from IMERG satellite rain and ERA5-Land soil moisture (with an Isolation
  Forest for unusual rain), times each hotspot's static vulnerability; warning
  levels GREEN / YELLOW / ORANGE / RED with MCG actions. Relative severity, not a
  probability, and not validated against outcomes (see `flood_ml_engine/INTEGRATION.md`).
  Risk = hazard × (0.4 + 0.6 × V/100). Two uses on the site:
  - **Simulator (replay):** `GET /engine/at?date=` gives each hotspot's peak warning in
    the same two 08:30-to-08:30 windows, from the IMERG rain recorded then. It is a
    replay: that rain was measured afterwards, so it is not a forecast anyone had at
    the time. It reproduces the engine's own stored results exactly
    (`scripts/engine_replay_check.py`, `docs/ENGINE_REPLAY_CHECK.md`).
  - **Live (forecast):** `GET /engine/live` runs the engine's ERA5 model (the IMERG
    model needs half-hourly rain rates no forecast gives) on Open-Meteo forecasts at
    its 5 cells: hourly rain from ECMWF IFS, GFS and ICON, each scored separately,
    with 168 h of history from the same models' recent runs, ECMWF IFS 0–7 cm soil
    moisture, rain moved back 1 h to the engine's [H, H+1) hours, and inputs
    quantile-mapped to its ERA5 training data (`scripts/engine_live_calibration.py`,
    `docs/ENGINE_LIVE_CALIBRATION.md`). Missing hours stay missing. The colour is the
    level most models reach; every model's level is shown. Computed once an hour.
    Open-Meteo refuses Render's address at times, so the scheduled job
    (`forecast.yml`, `python -m api.engine_live push`) saves the raw forecast to
    the database and the server scores that copy (at most 23 h old) when it can't
    fetch. Not validated on forecasts.
  The map's MCG points are joined to the engine's list by place and name, else by
  serial number (`docs/ENGINE_MAPPING_AUDIT.md`). `GET /engine/hotspots` gives the
  static vulnerability, shown on every MCG point. In simulator mode, route checks
  weigh an MCG point by its engine level (Red 5, Orange 3, Yellow 1.5, Green 1).
  Agrim Sathi gets the engine's counts and worst places (live: only once the hourly
  run exists). Historical event-alignment figures (About > Sources) come from the
  engine's stored results (`scripts/engine_metrics.py`).
- **Replay a day:** any monsoon day 2018–2026 with rain, from
  `data/model/replay_days.csv` (ECMWF, IST calendar day). Upstream rain is
  the average over the hotspot and its upstream hotspots. Curated days live
  in `data/model/replay_events.json` (`python -m model.replay`). Each is
  marked either **model record** (wettest days, derived from the data) or
  **team** (dates the team picked; add sourced flood reports before
  presenting one as a confirmed flood).
- **Quick-storm names** ("once a monsoon", "once a decade") come from
  the same rarity scale as the score, measured at a typical hotspot.
- **Block a drain:** tick one or more outfalls from the critical-points list
  (or tap them on the map). Every hotspot whose water passes through a
  blocked outfall gets **+20 points** (part F above) and the driver "A drain
  downstream is blocked (simulated)". Blocking Hero Honda Chowk's outfall
  affects 6 hotspots; at 40 mm in 24 h that turns 0 Red into 6 Red.
  `POST /simulate` takes `"blocked": ["<outfall id>", ...]`.

## Backtest: would the rules have caught past floods?

`model/backtest.py`, served by `GET /backtest` and the About → Backtest page.
It replays each reported flood day through the same rules (ECMWF record
rain for that IST day) and lists, per hotspot-day, whether it was caught
(Red or Amber) and, if missed, why:

| Miss reason | Rarity of the model's rain that day |
|-------------|-------------------------------------|
| Model saw little rain | below the 90th percentile of the spot's record (e < 1) |
| Model saw moderate rain | 90th–99th percentile (1 ≤ e < 2) |
| Model saw extreme rain | above the 99th percentile; the rules should have caught it |

**The result only uses reviewed reports** (`data/incidents.csv`). Until a
person has checked the 48 news candidates, the page says "Not published
yet". The API also returns `unreviewed_preview`: the same rules on the
candidates still pending review (`python -m model.backtest --candidates`),
**12 of 39 caught**; 27 missed (7 little rain, 20 moderate, 0 extreme);
8 have no map pin and are skipped. The Backtest and Data pages show it from
that one field, always labelled "Unreviewed: an early check, not a result",
and never mixed into the result. To review: docs/REVIEWING_NEWS_REPORTS.md.

## Tier B: XGBoost + SHAP (milestone 6)

Code: `model/labels.py`, `model/features.py`, `model/train.py`, `model/ml.py`.
Run `python -m model.train` after adding labels.

- **Labels (real only):** `data/incidents.csv` (sourced reports) plus officer
  reports from the MCG desk. If two reports cover the same hotspot and day,
  it counts as flooded if either says so.
- **Features:** rain on the day (ECMWF record), how rare that rain is at the
  hotspot, terrain, and the rule score, so the model learns corrections to
  the rules.
- **Minimum to train:** 30 usable labels, with at least 8 floods and 8 dry
  cases, from 3 or more storm days. Below that, nothing is trained, any old
  model file is deleted, and the app says "Not trained".
- **Check:** cross-validation that holds out whole storm days, comparing
  precision (alarms that were right) and recall (floods caught) for the
  model and for the rules on the same events.
- **Explanations:** SHAP values from XGBoost itself (`pred_contribs`). The
  top three are shown in plain words. The server doesn't need the `shap` package.
- **Role:** the rules still set Red/Amber/Green. The model adds a probability
  (not yet calibrated) and its reasons, until the team decides it should lead.

### Collecting labels

`data/incidents_candidates.csv` holds **48 candidate flood reports from news
coverage** (9 storm days, 16 hotspots), each with its source link and what
the article says. Two of the days (19 Aug 2020, 9 Jul 2023) came from the
public India Flood Inventory (`python -m pipeline.fetch_ifi`). It records
floods per district, not per hotspot, so its dates were used to find
hotspot-level news reports.

**No public dataset has dated, hotspot-level waterlogging for Gurugram.**
(Checked 8 Nov 2026: national inventories are district-level; MCG's lists of
154–159 waterlogging points are reported only as counts; citizen apps such
as IIT Delhi's Aab Prahari don't publish data.) The best remaining source is
MCG/GMDA itself: the graded list of 159 hotspots and the location lists
compiled after storms. Ask for them directly, or file an RTI request. They are **not** training data until a team member checks
each one and accepts it with `python -m pipeline.review_candidates`.

News almost only reports floods. The model also needs **dry cases** ("rain
fell, this hotspot stayed clear"), which mostly come from officers' "Report"
form on the MCG desk after each storm.

### Early check of the rules against the candidates (unreviewed, 8 Nov 2026)

On the 39 candidate hotspot-days that have a map pin, the rules gave 5 Red,
7 Amber and 27 Green: **12 of 39 reported floods flagged.** All the misses
are on days when the model's rain was far below what the city reported.
For example: 9 Jul 2023, model 12–21 mm, reports of 150 mm. 11 Aug 2024,
model 11–16 mm, the city reported 53 mm by 8:30 am. 9 Jul 2025, model
7–11 mm, 2.5 ft of water at Subhash Chowk. This confirms the main limit: global-model rain
misses short cloudbursts. Fixes worth trying, in order: (1) lower the rain
thresholds using reviewed labels; (2) add gauge rain (IMD AWS / district
gauges) for past events; (3) a nowcast feed for the last few hours before
rain.
