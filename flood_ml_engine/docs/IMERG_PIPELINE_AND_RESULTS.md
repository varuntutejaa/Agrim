# IMERG full extraction and revised hazard model: run guide

This pipeline replaces ERA5-Land rainfall with IMERG V07 rainfall, keeps ERA5-Land soil moisture, retrains the anomaly model, recalibrates the hazard index and re-runs the risk engine. **The ERA5-only model stays in `hazard_out/` and `risk_out/` for comparison.**

## 1. Earth Engine export: `gee_imerg_full_extract.js`

**What carries over from the validated event script (v2):**
- band `precipitation`
- named reducer outputs (`forEach`), which fixed the empty-column bug
- sampling at real hotspot coordinates on IMERG's own grid
- `precip_mm_30min` = rate × 0.5
- `image_status` kept on every row
- no `unmask()`, so missing values stay empty

**The 5 IMERG cells are fixed** to the IDs in the validated `imerg_hotspot_cell_mapping.csv`. For each cell the script samples the hotspot nearest the cell centre, 1.2–4.4 km from any edge:

| Cell | Hotspot used |
|---|---|
| I_614.50_2570.50 | #17 |
| I_615.50_2569.50 | #19 |
| I_615.50_2570.50 | #44 |
| I_615.50_2571.50 | #78 |
| I_616.50_2570.50 | #74 |

Console check 0 confirms that each point's grid position matches its cell ID.

**Windows:** in UTC, matching the ERA5 features, from 25 May 00:00 to 1 Oct 00:00 each year. There is one export task per window, 20 in total. Only 4 light checks run, all on a single half-hour, with no checks across the whole collection.

**Expected export rows (5 cells, no gaps)**

| File | Half-hours | Rows |
|---|---|---|
| `imerg_halfhourly_YYYY_00_lookback.csv` (25–31 May) | 336 | **1,680** |
| `imerg_halfhourly_YYYY_06.csv` | 1,440 | **7,200** |
| `imerg_halfhourly_YYYY_07.csv` | 1,488 | **7,440** |
| `imerg_halfhourly_YYYY_08.csv` | 1,488 | **7,440** |
| `imerg_halfhourly_YYYY_09.csv` | 1,440 | **7,200** |
| per year | 6,192 | 30,960 |
| **2023–2026 total (20 files)** | | **123,840** |

**Downstream rows:**

| Table | Rows | How |
|---|---|---|
| Hourly cell table | 61,920 | 5 cells × 12,384 h |
| Unit-hours, season only | 152,256 | 13 weather units × 2,928 h × 4 years |
| Hotspot-hour risk | 1,534,272 | 131 hotspots × 11,712 h |

**Status:** the 2026 rows are expected to be `provisional` (IMERG's early version, not yet adjusted to rain gauges). The 2023–2025 rows should be `permanent`, as in the event export.

## 2. Run

```bash
bash run_imerg_pipeline.sh <folder with the 20 imerg_halfhourly_*.csv files>
```

This runs four steps in order:
1. `imerg_preprocess.py`: checks the data and builds features.
2. `rainfall_hazard_model_imerg.py`: anomaly model and hazard index.
3. `risk_engine.py`, using `--mapping imerg_features/weather_unit_mapping.csv`.
4. `compare_risk_models.py`: compares the ERA5-only and IMERG models.

All four were tested end to end on **synthetic** files to check the code: row counts, the leakage test, flag handling, and that the ERA5 outputs stay unchanged. No real IMERG results exist until the export is run.

## 3. Preprocessing: `imerg_preprocess.py`

**Checks:**
- rows per file against the table above
- 30-minute intervals starting on :00 or :30
- `time_ms` agrees with the timestamp
- duplicates (conflicting ones are dropped)
- `precip_mm_30min` equals 0.5 × rate
- negative or implausible rates (> 250 mm/h) are set to missing and flagged
- provisional status

**Timing:**
- A half-hour stamped T covers [T, T+30 min).
- The hour [H, H+1) is the sum of the two half-hours starting at H:00 and H:30. It becomes available at **H+1**, which is the prediction time.
- Soil moisture is the ERA5 value at H, i.e. the state one hour before the prediction time.
- A leakage test recomputes 150 random rows with all later data removed and requires identical values.

**Features:**
- rainfall totals over 1, 3, 6, 24, 48 and 168 hours
- maximum single hour in the last 24 h
- **highest 30-minute rate in the last 3 h**, new because IMERG has half-hourly detail
- missing hours in the last 168 h
- whether any provisional data falls in the 168-hour window

**Missing data:**
- An hour with a missing half-hour is left empty.
- A rolling feature is empty if any hour in its window is missing.
- Nothing is filled in.

**Weather units:** each unit is an IMERG rainfall cell × an ERA5 soil-moisture cell, taken from the two hotspot mappings. There are **13 units**. Hotspots in the same unit get identical weather, so the model trains on unique unit-hours.

**`data_flag`:** `ok`, `imerg_missing`, `era5_soil_moisture_missing` or `imerg_provisional`. It is passed through to every hazard and risk row.

## 4. Revised hazard model: `rainfall_hazard_model_imerg.py`

**Isolation Forest:**
- **Features (9):** rainfall totals over 1, 3, 6, 24, 48 and 168 h; maximum hour in the last 24 h; highest 30-minute rate in the last 3 h; soil moisture. Rainfall features use log1p.
- **Data:** trained on unique unit-hours from 2023–2025, with 2026 held out.
- **Settings:** as in the ERA5 model, with an 18-configuration sensitivity grid.

**Hazard index:** same structure and weights as the ERA5 model, so any difference comes from the rainfall source:

H = 100 × (0.45 I + 0.35 A + 0.20 N) × (0.6 + 0.4 W)

**Thresholds are re-derived from IMERG's 2023–25 distribution; none are copied from ERA5:**

| Component | Feature | Ramp starts | Ramp ends |
|---|---|---|---|
| Intensity I | 3-h IMERG total | 80th percentile | 99.7th percentile |
| Accumulation A | 24-h IMERG total | 80th percentile | 99.7th percentile |
| Wetness W | ERA5 soil moisture | 25th percentile | 99th percentile |
| Rain gate for anomaly N | 24-h IMERG total | 50th percentile | 90th percentile |

- **Why these percentiles:** the 80th percentile means "the wettest 20% of hours start to count", and the 99.7th roughly means "the most extreme ~1 day per cell per season".
- **Where the numbers go:** the actual values are written to `models/hazard_model_imerg_config.json` and the run summary.
- **Response checks:** dry gives 0, and the score never decreases as rainfall increases. Both are enforced in the code.

**Comparison on the 16 documented dates:** `hazard_model_comparison_16_dates.csv` puts the IMERG and ERA5 daily hazard, band and within-year rank side by side, plus a flag for any provisional data. It is **descriptive**: rainfall and hazard on dates when floods were reported. It is not a flood-prediction accuracy figure, and undocumented dates are unknown, not "no flood".

## 5. Risk and comparison

- **Risk engine:** `risk_engine.py` runs unchanged, with the unit mapping.
  - Missing IMERG data gives a hazard band of `unavailable` and a warning of **UNAVAILABLE**, not GREEN.
  - Provisional hours carry the `weather_qc:imerg_provisional` flag.
  - Dry weather is still always GREEN.
- **Model comparison:** `compare_risk_models.py` writes two files:
  - `event_day_warnings_era5_vs_imerg.csv`: warning counts for each documented date.
  - `hotspot_rankings_era5_vs_imerg.csv`: both rankings side by side, plus their rank correlation and top-20 overlap.

## 6. Caveats

- **Provisional 2026 data:** it is the early version, not yet adjusted to rain gauges. Re-export 2026 when the final version is published (about 3.5 months after each month) and rerun.
- **IMERG is still an average over about 10 km.** On the event windows its highest 30-minute rate was 21 mm/h, while the reports describe up to around 100 mm/h. Treat the thresholds as relative, not as physical warning limits.
- **Recalibrating against the IMERG distribution changes the bands' meaning.** "Severe" now means the most extreme ~0.3% of IMERG unit-hours. So compare the two models on rankings and event-day patterns, not on raw band counts.

---

## 7. Results on the real export (7 Dec 2026)

### Data

| Check | Result |
|---|---|
| Files | 20 of 20 |
| Rows | **123,840 of 123,840**, matching every per-file count in the table above |
| Missing, negative or implausible values | 0 |
| Duplicates or timestamp mismatches | 0 |
| `precip_mm_30min` vs 0.5 × rate | exact match (difference about 1e-15) |
| Status | 2023–2025 all `permanent`; 2026 all `provisional` (30,960 rows) |
| Leakage test | passed on 150 rows |
| Unit-hours built | 152,256, of which `ok` 114,192 and `imerg_provisional` 38,064 |

**June–September rainfall per IMERG cell:**

| Year | Range across the 5 cells |
|---|---|
| 2023 | 440–502 mm |
| 2024 | 621–678 mm |
| 2025 | 760–798 mm |
| 2026 | 445–500 mm (provisional) |

### Thresholds recalibrated from IMERG 2023–25 (not copied from ERA5)

| Component | IMERG model | ERA5 model, for reference |
|---|---|---|
| Intensity: 3-h total | 0.22 → 21.3 mm | 0.5 → 15 mm |
| Accumulation: 24-h total | 7.6 → 69.6 mm | 2.5 → 64.5 mm |
| Wetness: soil moisture | 0.250 → 0.434 | 0.25 → 0.439 |
| Anomaly rain gate: 24-h | 0.62 → 15.8 mm | 1 → 10 mm |

**Isolation Forest sensitivity (18 configurations):**

| Metric | Range |
|---|---|
| Spearman ρ of 2026 scores vs base | 0.969 – 1.000 |
| Overlap (Jaccard) of the top-1% most unusual hours | 0.81 – 1.00 |
| Median day-rank of the 2026 documented dates | 0.90 – 0.94 |

All three are more stable than in the ERA5 model.

### 16 documented dates (`hazard_out_imerg/hazard_model_comparison_16_dates.csv`; descriptive only, not accuracy)

| | IMERG model | ERA5 model |
|---|---|---|
| 2026 out-of-sample dates (7): median day-rank | **0.95** | 0.89 |
| 2026 dates in the top 10% of days | **6 of 7** | 3 of 7 |
| 2026 dates in band *none* | **0** | 2 (24 and 25 Aug) |
| All 16 dates at *high* or *severe* | 12 | 8 |
| All 16 dates at *none* | 1 (6 Sep 2024) | 3 (4 Jul 2023, 24 and 25 Aug 2026) |

**Where the IMERG model is better:** 4 Jul 2023, 4 Sep 2024, 9 Jul 2025, 7 Jul 2026, 24 Aug and 25 Aug 2026, 5 Sep 2026.

**Where it is worse:**
- **6 Sep 2024:** IMERG has 3.5 mm in 24 h. The ERA5 model rates the day moderate, and 28 mm was reported.
- **31 Jul 2025, 1 Sep 2025:** the IMERG model rates these high, while the ERA5 model rated them severe.

**2026 days with high IMERG hazard and no documented event (candidates for a label search, not false alarms):**

| Date | IMERG hazard | IMERG 24-h rain |
|---|---|---|
| 6 Aug | 95.8 | 74 mm |
| 8 Aug | 95.3 | 80 mm |
| 22 Aug | 68.0 | 52 mm |

**The two sources disagree on 9 Jul 2026.** ERA5's wettest day of 2026 (172 mm, hazard 100) gets only 21 mm in IMERG, which is still provisional. Neither source should be taken as correct on that day without a gauge check.

### Risk (`risk_out_imerg/`) and comparison (`model_comparison/`)

**Dry weather:** hazard *none* always gives GREEN. With less than 1 mm of rain in 24 h, the highest risk score is 1.42.

**2026 hotspot-hours:**

| Warning | Share |
|---|---|
| GREEN | 95.9% |
| YELLOW | 2.1% |
| ORANGE | 1.4% |
| RED | 0.58% |

**Hotspots with a probable label on their documented date** (12 hotspot-days):

| Warning | IMERG model | ERA5 model |
|---|---|---|
| ORANGE or RED | 11 | 7 |
| YELLOW | 1 | 1 |
| GREEN | 0 | 5 |

This describes coverage; it is not an accuracy figure.

**Hotspot rankings:** the IMERG and ERA5 rankings agree closely (Spearman 0.969; 19 of the top 20 are the same). The ranking is driven mainly by static vulnerability.
- **New in the IMERG top 20:** Maruti Kunj (#73) ranks 1st and Bhondsi (#75) 6th. Both are in IMERG's southern cell, which had more rain.
- **Unchanged:** the old-city lanes (Laxman Vihar, Surat Nagar, Rajendra Park) remain the core.

**Recommendation:** use the IMERG model as the primary hazard source, with the ERA5 model kept alongside as a cross-check.
- **Flag for review** any day where the two disagree strongly (for example 9 Jul 2026, 6 Sep 2024).
- **Re-export 2026** when IMERG's final version is published, and rerun `run_imerg_pipeline.sh`.
