# INTEGRATION.md: using the flood-risk engine in a website backend

This engine scores **relative waterlogging risk** for the MCG-listed hotspots in Gurugram. It combines:
- **Static vulnerability**, based on terrain, land cover and the drainage causes MCG documented.
- **Dynamic rainfall hazard**, from IMERG rainfall plus ERA5-Land soil moisture, and an Isolation Forest anomaly model.

> **Scores are relative severity scales built from documented assumptions. They are not probabilities of waterlogging and have not been validated against flood outcomes**, because reliable ground-truth labels don't exist. Show them in the UI as risk levels, never as "X% chance of flooding".

---

## 1. Setup and loading the trained models

```bash
pip install -r requirements.txt          # scikit-learn must be 1.9.1 to load the saved models
python3 tests/smoke_test.py              # checks the models load and reproduce stored results
python3 examples/run_inference_example.py
```

```python
import sys; sys.path.insert(0, "flood_ml_engine/src")      # or: export PYTHONPATH=flood_ml_engine/src
from flood_engine import FloodRiskEngine

eng = FloodRiskEngine("imerg")   # primary model: IMERG rainfall + ERA5-Land soil moisture
ref = FloodRiskEngine("era5")    # comparison model: ERA5-Land only
```

**What the engine loads:**

| Component | File |
|---|---|
| Trained Isolation Forest | `models/isolation_forest_{imerg,era5}.joblib` |
| Features, thresholds, weights and anomaly reference distribution | `config/hazard_model_{imerg,era5}_config.json` |
| Vulnerability floor, warning matrix and actions | `config/risk_engine_config.json` |
| Static index for 155 hotspots | `data/hotspots/hotspot_vulnerability.csv` |
| Hotspot → weather unit (IMERG engine) | `data/mappings/weather_unit_mapping.csv` |
| Hotspot → ERA5 cell (ERA5 engine) | `data/mappings/era5_hotspot_grid_mapping.csv` |

**Nothing is retrained at load time.** The package root is found automatically from `src/flood_engine/`. To use a different location, set `FLOOD_ENGINE_ROOT=/path/to/flood_ml_engine` or pass `FloodRiskEngine(root=...)`. Load the engine once at startup; it takes about a second and the objects are reusable.

---

## 2. Inputs and outputs

### Spatial units

| Thing | Count | ID format |
|---|---|---|
| Hotspots | 155 in total; **131 scored** | `hotspot_id` |
| Hotspots not assessable (unverified or missing GPS) | 24 | — |
| IMERG rainfall cells (0.1°) | 5 | `I_<gy>_<gx>` |
| ERA5-Land soil-moisture cells (0.1°) | 5 | `G_<gy>_<gx>` |
| Weather units (IMERG cell × ERA5 cell) | 13 | `I_…\|G_…` |

`eng.unscored_hotspots()` lists the 24 that can't be scored. Hotspots in the same weather unit always share the same hazard.

### Hourly input for the IMERG engine

Two tables, built into weather units by `eng.unit_hourly()`:

| Table | Columns | Meaning |
|---|---|---|
| `rain_by_cell` | `imerg_cell_id`, `timestamp_utc`, `rain_1h_mm`, `max_30min_rate_mm_h` | `timestamp_utc` is the **start** of hour H (UTC). `rain_1h_mm` is rain in [H, H+1). `max_30min_rate_mm_h` is the larger of the two half-hour rates (mm/h). |
| `soil_by_cell` | `era5_cell_id`, `timestamp_utc`, `soil_moisture` | Volumetric soil water, top layer (0–7 cm, m³/m³), at hour H |

**History requirement:** each prediction needs **168 consecutive hours** of history per cell, because the 7-day total is a feature. If any hour in a window is missing, that feature is NaN and the hazard band becomes `unavailable_missing_weather`, with warning **UNAVAILABLE**. **Never fill missing rain with 0**; send the row with `null`.

**Prediction time:** the features at hour H describe the situation at **prediction time H + 1 h**. Prediction hours fall on the UTC hour, which is **HH:30 in IST**.

### Features built automatically by `eng.build_features()`

| Feature | Notes |
|---|---|
| Rainfall totals | over 1, 3, 6, 24, 48 and 168 h |
| Maximum single hour | in the last 24 h |
| `peak_30min_rate_3h_mm_h` | IMERG engine only |
| `soil_moisture` | at hour H |

Windows only look backwards, and this was verified by leakage tests.

### Output per hotspot and hour (`eng.risk()`)

| Field | Meaning |
|---|---|
| `hazard_index`, `hazard_band` | Rainfall hazard, 0–100. Bands: none < 10 ≤ low < 25 ≤ moderate < 50 ≤ high < 75 ≤ severe |
| `V` | Static vulnerability, 0–100, relative among the listed hotspots |
| `risk_score` | `hazard × (0.4 + 0.6 × V/100)` |
| `risk_score_lo`, `risk_score_hi` | Range for the 13 hotspots whose cause is unknown (equal to `risk_score` for the others) |
| `warning_level` | GREEN / YELLOW / ORANGE / RED / UNAVAILABLE |
| `warning_level_upper` | Precautionary level using the upper vulnerability bound |
| `recommended_action` | Operational action for the warning level, from `config/risk_engine_config.json` |
| `uncertainty_flags` | Any of the flags below, separated by `;` |

**Uncertainty flags:**
- `near_weather_cell_edge`
- `vulnerability_cause_unknown_range`
- `vulnerability_rank_unstable`
- `weather_qc:<flag>` (for example `imerg_provisional`, or `forecast` if you pass it)
- `hazard_unavailable`

---

## 3. Calculating one hotspot's risk score

```python
hourly = eng.unit_hourly(rain_by_cell, soil_by_cell)    # DataFrames as specified above
feats  = eng.build_features(hourly)                      # rolling features per unit
now    = feats[feats.prediction_time_utc == feats.prediction_time_utc.max()]
hz     = eng.hazard(now.reset_index(drop=True))          # unit hazard + components + anomaly percentile
risk   = eng.risk(hz)                                    # 131 hotspots
risk[risk.hotspot_id == 126]
```

**The calculation for one hotspot**, with all thresholds stored in the config files:

1. **Components (each 0–1):**
   - intensity = ramp(3-h rain, 0.22 → 21.3 mm)
   - accumulation = ramp(24-h rain, 7.6 → 69.6 mm)
   - wetness = ramp(soil moisture, 0.25 → 0.434)
   - wet anomaly = ramp(Isolation Forest percentile, 0.90 → 1.00) × ramp(24-h rain, 0.62 → 15.8 mm)
2. **Hazard** = 100 × (0.45·intensity + 0.35·accumulation + 0.20·wet anomaly) × (0.6 + 0.4·wetness)
3. **Risk** = hazard × (0.4 + 0.6 × V/100)
4. **Warning level** comes from `warning_matrix[hazard_band][vulnerability quartile]`.
   - Quartile cut points: V = 50.3 / 59.3 / 70.2.
   - Hazard band *none* always gives GREEN, so high vulnerability alone never raises a warning.

**Example output** from `examples/run_inference_example.py`, with real data for 9 Jul 2025 at 21:30 IST:

> #126 Laxman Vihar: hazard 66.3 × (0.4 + 0.6 × 85.9/100) = risk 60.6 → RED

**Reproducibility:** the engine reproduces the pipeline's stored hazard to within 0.06 index points. The small difference comes from mapping anomaly scores to percentiles through the saved 1,001-point reference quantiles.

---

## 4. Integrating live weather forecasts

The models were calibrated on **historical IMERG (final version) and ERA5-Land reanalysis**. Live inputs differ, so:

1. **Rainfall now and in the recent past:**
   - **IMERG Early or Late run:** about 4 h and 14 h behind real time respectively, on the same grid. Sample it with the same 5 points (`src/gee/gee_imerg_full_extract.js` shows how) or the NASA GES DISC API.
   - **Gauge or radar** for the city, if available.
2. **Forecast hours:** take hourly precipitation from a forecast provider (for example IMD, ECMWF or GFS) at the 5 sampling points listed in `data/mappings/imerg_hotspot_cell_mapping.csv`.
   - Append the forecast hours after the observed history and keep 168 h in total.
   - Pass `data_flag="forecast"` so every output carries `weather_qc:forecast`.
3. **Soil moisture:** ERA5-Land is published about 5 days late. For live use, take the latest ERA5-Land value, or a forecast model's top-layer soil moisture, and flag it. Wetness can only scale the rain-driven score between ×0.6 and ×1.0, so an approximate value has limited effect.
4. **Distribution shift:**
   - Forecast rainfall is smoother, and timed differently, than IMERG.
   - Expect live hazard to under- or over-shoot compared with the replays.
   - Recalibrate the thresholds once a season of forecast-vs-observed data has been collected. The pipeline scripts in `src/pipeline/` do this.
5. **Re-scoring:** run once an hour. The hazard depends only on the 13 units, so scoring is cheap; join it to hotspots with `eng.risk()`.

---

## 5. Backend API

`src/flood_engine/service.py` holds framework-agnostic handlers that return JSON-safe dicts, and these are tested. `src/api_example.py` wraps them in **FastAPI**. FastAPI itself wasn't available in the build environment, so test it in yours.

```bash
pip install fastapi uvicorn
cd flood_ml_engine && PYTHONPATH=src uvicorn api_example:app --app-dir src --port 8000
```

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | Engine status, features, thresholds, disclaimer |
| GET | `/hotspots` | 155 hotspots with coordinates, vulnerability, status, cluster and main driver |
| GET | `/hotspots/{id}` | One hotspot and its historical risk ranking |
| GET | `/rankings?limit=20` | Historical ranking (IMERG model, 2023–26 season hours) |
| POST | `/risk/score` | Current risk from `rain_by_cell` and `soil_by_cell` (≥ 168 h); optional `prediction_time_utc` and `data_flag` |
| GET | `/replay/{YYYY-MM-DD}?source=imerg\|era5` | Peak warning for each hotspot on a stored IST day |

Every response includes the `disclaimer`. Recommendations:
- **Cache** `/hotspots` and `/rankings`.
- **Score `/risk/score` once an hour** and serve the cached result to map clients.
- **Show** `uncertainty_flags` and UNAVAILABLE states in the UI; don't hide them.

---

## 6. Historical event replays

```python
hourly, peak = eng.replay("2026-08-07")    # any IST day Jun-Sep 2023-2026; from stored features
peak.warning_level.value_counts()          # {'RED': 122, 'ORANGE': 9}
FloodRiskEngine("era5").replay("2024-08-11")
```

**Data sources for replays:**

| Data | File |
|---|---|
| Stored IMERG features | `data/weather/imerg/imerg_features_unit.csv.gz` |
| Stored ERA5 features | `data/weather/era5/weather_features_grid.csv.gz` |
| The 16 documented flood dates, with sources | `data/events/historical_flood_events.csv` |
| IMERG vs ERA5 hazard on those dates | `results/hazard_imerg/hazard_model_comparison_16_dates.csv` |
| Warnings per date for both models | `results/model_comparison/event_day_warnings_era5_vs_imerg.csv` |

**Reading replays:** a documented flood date is an observation, not a label for scoring. A date with no news coverage is **unknown**, not "no flood". Don't present replays as accuracy.

---

## 7. Known limitations and assumptions

1. **No validation against outcomes.** Weights, thresholds, bands and the warning matrix are documented expert assumptions; see `config/` and `docs/`. The only verified historical hotspot, #150 Sheetla Mandir Road, can't be scored until its coordinates are verified.
2. **Coarse rainfall.** IMERG and ERA5 are averages over about 10 km. Point reports of 70–100 mm/h reach only about 20 mm/h in IMERG. Hotspots in the same unit get identical hazard, so differences between them come only from static vulnerability.
3. **2026 IMERG is provisional** (the early version, not yet gauge-adjusted) and is flagged. Re-export it once the final version is published and run `src/pipeline/run_imerg_pipeline.sh`.
4. **IMERG misses some storms.** For example, 6 Sep 2024 scores *none* despite 28 mm reported. The two sources also disagree on some days (9 Jul 2026). Keep the ERA5 engine as a cross-check and flag big disagreements.
5. **Static data limits:**
   - 24 hotspots have unverified coordinates.
   - 13 have an unknown MCG cause (risk is shown as a range).
   - Duplicate inventory entries are kept: 78/79, 125/141, 129/130.
   - SRTM terrain is from 2000 and measures building tops, so it carries little weight.
6. **Live use changes the input distribution** (see §4).
7. **Time zones:** all times are UTC internally. IST = UTC + 5:30, so prediction hours fall at HH:30 IST.

See `README.md` for the package layout and `docs/` for the full methodology and metadata.
