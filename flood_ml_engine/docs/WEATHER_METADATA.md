# Phase 4: Historical weather data (ERA5-Land), documentation

**Files**
- `gee_weather_extract.js`: the Earth Engine export script. The 131 eligible hotspots are built in.
- `weather_preprocess.py`: validates the exports, builds rolling features that never use later data, and attaches the static hotspot features.
- `hotspots_enriched_final.csv`: the static features. All 48 columns are kept in the output.

---

## 1. How to export and process

1. **Run the script.**
   - Open <https://code.earthengine.google.com>, create a new script, paste in `gee_weather_extract.js` and click **Run**.
2. **Check the Console output.**
   - Unique ERA5-Land cells: about 5.
   - Hotspots per cell.
   - For every export window, the number of images found against the number of hours expected. The expected counts are:
     - 168 for the 7-day lookback (25–31 May)
     - 720 for June
     - 744 for July
     - 744 for August
     - 720 for September

   If the 2026 counts are short, Earth Engine hasn't ingested those hours yet. The files will just be shorter, and nothing gets filled in.
3. **Start the tasks.**
   - Open the **Tasks** tab and click **Run** on every task. With the default monthly split there are 25 tasks:
     - 1 `hotspot_grid_mapping`
     - 20 `era5land_hourly_YYYY_MM` (each year's lookback plus June to September)
     - 4 `era5land_daily_check_YYYY`
   - With `CONFIG.split = 'year'` there are 9 tasks.
   - Each hourly task exports roughly 5 cells × 744 hours, about 3,700 rows. That is well under Earth Engine's limits.
4. **Download the files.**
   - Download every CSV from the Google Drive folder `era5land_gurugram_hotspots` into one local folder, for example `era5_raw/`.
5. **Run the preprocessing.** It needs Python 3.9 or later with pandas and numpy.
   ```bash
   python3 weather_preprocess.py --weather-dir era5_raw --static hotspots_enriched_final.csv --out-dir weather_out
   ```
   It takes about 1–2 minutes and writes:

   | File | Contents |
   |---|---|
   | `weather_grid_hourly_clean.csv` | The validated hourly series for each cell. Missing hours are included as empty values and flagged. |
   | `weather_features_grid.csv` | The rolling features, one row per cell and prediction hour, about 5 × 11,712 rows. |
   | `weather_features_hotspot.csv.gz` | The same features for each of the 131 hotspots, with all static columns. About 1.53 million rows: 131 × 4 seasons × 2,928 hours. |
   | `weather_qc_report.md` and `weather_qc_issues.csv` | Completeness, anomalies, the daily cross-check and the leakage test result. |

---

## 2. Data source

| Item | Value |
|---|---|
| Dataset | ECMWF ERA5-Land hourly, Earth Engine asset `ECMWF/ERA5_LAND/HOURLY` (Copernicus Climate Change Service) |
| Rainfall band | `total_precipitation_hourly`, metres of water per hour. The script multiplies by 1000 to get mm. This is Earth Engine's hourly version of the running daily total `total_precipitation`. |
| Soil moisture band | `volumetric_soil_water_layer_1`, in m³/m³, for the top soil layer (0–7 cm), at that instant |
| Spatial resolution | 0.1° native grid, about 11.1 km north–south and 9.8 km east–west at 28.4°N |
| Time resolution | Hourly, in UTC |
| Period extracted | 25 May 00:00 to 30 Sep 23:00 UTC for each of 2023, 2024, 2025 and 2026. 25–31 May is the 7-day lookback, used only to warm up the rolling features. |
| Sampling | The script reads the value of the native grid cell the hotspot falls in, with no resampling or interpolation. Each cell is extracted once. |
| Daily QC source | `ECMWF/ERA5_LAND/DAILY_AGGR`, band `total_precipitation_sum` |

### Hotspots and grid cells

- The 131 hotspots fall into only **5 ERA5-Land cells**. The Earth Engine `hotspot_grid_mapping` export gives the exact assignment.
- Hotspots in the same cell get **identical weather**. So the weather features can tell different times apart, but not neighbouring hotspots. Differences between hotspots have to come from the static features.
- About 28–29 hotspots are within 500 m of a cell edge, shown in the `near_cell_edge` column. Their cell assignment depends on a few hundred metres of coordinate accuracy.

---

## 3. Features built (one row per hotspot per hour)

| Column | Definition |
|---|---|
| `prediction_time_utc` / `prediction_time_ist` | The time at which the features are known. IST is UTC + 5:30. |
| `timestamp_utc` | The start of the most recent completed ERA5-Land hour, equal to `prediction_time_utc − 1 h` |
| `rainfall_mm` | Rainfall in that hour |
| `soil_moisture` | Top-layer soil moisture at `timestamp_utc`, i.e. one hour before the prediction time |
| `rain_3h_mm`, `rain_6h_mm`, `rain_24h_mm`, `rain_48h_mm`, `rain_7d_mm` | Total rainfall over the last 3, 6, 24, 48 and 168 completed hours |
| `rain_*_valid_hours` | How many hours in each window had data |
| `rain_max_1h_24h_mm` | The largest single-hour rainfall in the last 24 completed hours |
| `obs_missing`, `qc_flag` | The validation status of the latest hour |
| `weather_grid_id`, `dist_to_cell_edge_km`, `near_cell_edge` | The cell assignment and how close the hotspot is to a cell edge |
| *(48 static columns)* | Everything from `hotspots_enriched_final.csv`, unchanged |

### Preventing future data from leaking into features

- **Rainfall is counted only once its hour has ended.** Each hourly rainfall value is an accumulation over one hour. The script treats the value stamped *T* as covering *T* to *T* + 1 h and makes it available only at *T* + 1 h. Every rolling window ends at the prediction time and only looks backwards. This assumption is safe whichever way Earth Engine labels the hour. If ERA5-Land actually stamps the hour at its end, the only cost is one hour of extra lag.
- **The daily cross-check shows which way the data is labelled.** It compares hourly sums with the daily aggregate under both labelling assumptions, and the report says which one matches.
- **There is a built-in test.** The script picks random rows, deletes all data that becomes available after each row's time, recomputes the features, and requires them to be identical. It stops with an error if any value changes.
- **The lookback rows are only for warm-up.** Feature rows start at 1 Jun 01:00 UTC, so even the first June row has a full 7-day window.

### Missing data

- Missing hours are inserted as empty values and flagged `missing_hour`. They are **never filled in**.
- By default, a rolling feature is empty if any hour in its window is missing. `--min-coverage 0.9` would allow 10% of hours to be missing, as a deliberate choice.
- No waterlogging target column is created. Labels have to come from real incident records, such as MCG Swachhta app complaints, the 1800-180-1817 helpline, news reports or field logs. Join them to `hotspot_id` and `prediction_time_utc` yourself, and only use incidents reported **after** the prediction time as positives.

### Validation checks

| Check | Action |
|---|---|
| Timestamps that can't be read, aren't on the hour, or disagree with `time_ms` | Row dropped and logged |
| Duplicate cell and hour | Identical copies merged. Conflicting copies dropped and logged. |
| Missing hours within each season's window | Inserted as empty values and logged |
| Rainfall between −0.01 and 0 mm, a small negative left over from Earth Engine converting running totals to hourly values | Set to 0 and logged |
| Rainfall below −0.01 mm | Set to empty and logged |
| Rainfall above 100 mm in one hour | **Kept** and flagged |
| The same non-zero rainfall value repeated for 12 or more hours | Flagged |
| Robust z-score above 15 among an hour's wet values for that cell | Flagged |
| Soil moisture outside 0–0.8 m³/m³ | Set to empty and logged |
| Hourly totals vs `DAILY_AGGR` | Disagreements larger than 0.5 mm or 5% are logged |

---

## 4. Limitations

1. **The grid is far coarser than a hotspot.**
   - Each ERA5-Land cell is about 100 km², while a hotspot is a single road or lane.
   - Monsoon rain over Gurugram is often convective, with storms smaller than one cell. A storm can flood one sector while the cell average stays modest, or the reverse.
2. **Short, intense bursts are underestimated.**
   - ERA5-Land precipitation comes from the ERA5 atmospheric model at about 31 km, adjusted to the finer grid.
   - Reanalysis is known to smooth and underestimate short, intense convective rain and to misplace peaks in time by an hour or more.
   - So `rain_max_1h_24h_mm` and `rain_3h_mm` will understate the bursts that actually cause urban flooding.
   - Where available, compare against IMD rain gauges (Gurugram observatory), IMERG, or MCG's own rain gauges.
3. **The soil model doesn't represent paved surfaces.** ERA5-Land treats each cell as natural land cover and has no paved urban surface. In a city that is over 80% built-up around most hotspots, top-layer soil moisture is a regional wetness signal, not a measure of local drainage or infiltration.
4. **Reanalysis is not a forecast.**
   - ERA5-Land is a **historical reconstruction**. It is built after the fact by combining a weather model with observations assimilated at the time.
   - It is consistent over time, but it is not what a live system would have at prediction time.
   - A deployed early-warning model would receive **forecasts or nowcasts** instead, such as ECMWF IFS, NCEP GFS, IMD forecasts, or radar or satellite nowcasts. Those have their own errors, biases and lead-time-dependent skill.
   - A model trained only on reanalysis will look better in testing than it performs live. Before deployment, retrain or recalibrate it on archived forecast data, or at least test it with forecast inputs.
5. **Recent data arrives late.**
   - ECMWF publishes ERA5-Land about 5 days behind real time, and Earth Engine adds its own delay of weeks to a few months.
   - Late-2026 hours may be missing. The validator reports the last hour present.
   - ERA5-Land can't drive real-time predictions directly.
6. **Times are in UTC.** IST is UTC + 5:30, so a "1 June" season in UTC starts at 05:30 IST. Use `prediction_time_ist` for daily or diurnal features and when matching complaint logs.
7. **Hotspot locations are uncertain.** The 24 hotspots excluded for unverified coordinates have no weather rows yet. Once their coordinates are verified, add them to the `hotspots` list in the Earth Engine script and re-export. Because the cells are large, they will almost certainly fall in the same 5 cells.
8. **Four seasons is a small sample.** It covers only a handful of extreme rain events per cell, which limits how well the model can learn rare, high-intensity cases.

---

## 5. Test of the preprocessing script

`weather_preprocess.py` was tested on **synthetic** hourly series, which were thrown away afterwards and not delivered. The test data included 10 missing hours, a duplicate row, negative rainfall values, a 150 mm/h value and an out-of-range soil moisture value.

All of these were detected and handled as described above.
- The rolling 3 h and 24 h totals and the 24 h maximum matched hand calculations.
- Every feature row was exactly one hour after the observation it uses.
- The leakage test passed.
- The daily cross-check correctly identified the labelling convention of the test data.

No real ERA5-Land values have been produced yet. They come from your Earth Engine export.
