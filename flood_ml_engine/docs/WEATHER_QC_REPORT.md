# Weather QC report (ERA5-Land hourly)

- Static file: 155 hotspots, 48 columns
- Mapping file: hotspot_grid_mapping.csv
- Mapping: 131 hotspots -> 5 cells; duplicate hotspot_id: 0; eligible not mapped: []; mapped but not eligible: []
- Hotspots within 500 m of a cell edge: 28
- Loaded 20 hourly files, 61,920 rows, 5 grid cells
- timestamp_utc vs time_ms mismatches: 0
- Unparseable timestamps: 0; not on the hour: 0

### Grid cells
- G_615.50_2570.50: centre 28.5 N, 77.0 E; hotspots mapped: 58; rows: 12,384
- G_615.50_2571.50: centre 28.5 N, 77.1 E; hotspots mapped: 20; rows: 12,384
- G_616.50_2570.50: centre 28.4 N, 77.0 E; hotspots mapped: 19; rows: 12,384
- G_616.50_2571.50: centre 28.4 N, 77.1 E; hotspots mapped: 33; rows: 12,384
- G_617.50_2571.50: centre 28.3 N, 77.1 E; hotspots mapped: 1; rows: 12,384

- Non-null rainfall values: 61,920 of 61,920; non-null soil moisture: 61,920 of 61,920

### Completeness per grid cell and season (hours present / expected)
                       expected  missing  present_pct
weather_grid_id  year                                
G_615.50_2570.50 2023      3096        0        100.0
                 2024      3096        0        100.0
                 2025      3096        0        100.0
                 2026      3096        0        100.0
G_615.50_2571.50 2023      3096        0        100.0
                 2024      3096        0        100.0
                 2025      3096        0        100.0
                 2026      3096        0        100.0
G_616.50_2570.50 2023      3096        0        100.0
                 2024      3096        0        100.0
                 2025      3096        0        100.0
                 2026      3096        0        100.0
G_616.50_2571.50 2023      3096        0        100.0
                 2024      3096        0        100.0
                 2025      3096        0        100.0
                 2026      3096        0        100.0
G_617.50_2571.50 2023      3096        0        100.0
                 2024      3096        0        100.0
                 2025      3096        0        100.0
                 2026      3096        0        100.0

- Last hour present in the export: 2026-09-30 23:00:00+00:00
- QC flag counts:
tiny_negative_rain_set_0    930
rain_robust_z_gt_15         219
- Daily check files: 4, 2,580 rows, non-null daily totals: 0
- Daily cross-check: not possible (no non-null values to compare)

- Leakage test passed on 200 random (grid, time) rows: features unchanged when all later observations are removed.

### Feature completeness (season rows)
                    missing_rows     of
rain_3h_mm                     0  58560
rain_6h_mm                     0  58560
rain_24h_mm                    0  58560
rain_48h_mm                    0  58560
rain_7d_mm                     0  58560
rain_max_1h_24h_mm             0  58560
soil_moisture                  0  58560

### Grid-level feature summary
                      count    mean     std    min    25%     50%     75%      max
rainfall_mm         58560.0   0.221   0.827  0.000  0.000   0.001   0.083   20.496
rain_3h_mm          58560.0   0.664   2.205  0.000  0.000   0.022   0.345   60.677
rain_6h_mm          58560.0   1.329   3.945  0.000  0.001   0.107   0.931  117.255
rain_24h_mm         58560.0   5.318  11.483  0.000  0.145   1.419   5.804  179.765
rain_48h_mm         58560.0  10.636  18.798  0.000  0.583   3.961  12.617  210.218
rain_7d_mm          58560.0  37.422  42.010  0.003  6.875  22.236  51.973  245.826
rain_max_1h_24h_mm  58560.0   1.380   2.137  0.000  0.069   0.485   1.835   20.496
soil_moisture       58560.0   0.306   0.090  0.122  0.239   0.326   0.383    0.439

- Wrote weather_out_v2/weather_features_hotspot.csv.gz: 1,534,272 rows = 131 hotspots x 11,712 hourly prediction times; 69 columns (47 static columns preserved)
- No waterlogging target label was created. Join real incident records (hotspot_id, event time) to prediction_time_utc yourself.

## Addendum: run on corrected export (v2), 6 Dec 2026

- Input: 20 hourly files (`era5land_hourly_2026_08(1).csv` used; the older empty `era5land_hourly_2026_08.csv` excluded), GEE `hotspot_grid_mapping.csv` (identical to the grid-derived mapping).
- Daily cross-check: all 4 `era5land_daily_check_*` files are still empty (0/2,580 values), so the hourly-vs-daily check could NOT be run. Hourly totals are therefore unverified against DAILY_AGGR.
- `rain_robust_z_gt_15` (219 hours, all >= 5.6 mm/h) flags genuine heavy-rain hours relative to a wet-hour median of 0.38 mm; values were kept, not altered.
- Soil moisture tops out at 0.439 m3/m3 (ERA5-Land layer-1 saturation for this soil type); 0.4% of season hours sit at that cap.

### ERA5-Land rainfall on the 16 documented flood dates (IST calendar day, range over the 5 cells)

| Event | Reported (news/DC) | ERA5 daily total (mm) | Max hourly | Max 3 h | Max 24 h | Day percentile* |
|---|---|---|---|---|---|---|
| 2023-07-04 | 65 mm | 0.1–0.2 | 0.1 | 0.1 | 0.2 | 28.4 |
| 2023-07-09 | 71 mm (06-08h) | 18.3–23.8 | 5.1 | 8.1 | 51.0 | 95.7 |
| 2024-06-28 | 30 mm | 9.2–19.6 | 5.2 | 12.8 | 19.7 | 93.1 |
| 2024-08-11 | 53 mm (city); >200 mm Wazirabad | 24.3–32.6 | 5.1 | 13.1 | 42.4 | 97.8 |
| 2024-09-06 | 28 mm (05-10h) | 8.9–12.4 | 5.2 | 7.6 | 12.8 | 87.8 |
| 2025-07-09 | 133 mm/12 h; 103 mm 19:30-21:00 | 9.5–12.2 | 3.4 | 7.3 | 10.2 | 87.6 |
| 2025-07-31 | 66 mm | 29.4–33.9 | 9.8 | 21.0 | 33.9 | 98.0 |
| 2025-09-01 | >100 mm | 31.7–36.2 | 8.9 | 13.8 | 42.2 | 98.3 |
| 2026-07-07 | ~82 mm | 0.7–4.8 | 2.0 | 4.0 | 26.2 | 71.3 |
| 2026-07-28 | 35 mm/40 min | 17.0–21.0 | 6.1 | 10.4 | 28.9 | 94.3 |
| 2026-08-04 | n/a (~1 h rain) | 22.2–27.2 | 5.5 | 14.4 | 29.3 | 96.9 |
| 2026-08-07 | ~97 mm | 37.4–50.1 | 10.0 | 19.6 | 56.0 | 99.3 |
| 2026-08-25 | ~70 mm/35 min | 1.5–2.2 | 1.4 | 1.7 | 3.5 | 58.4 |
| 2026-09-05 | ~36 mm/1 h | 6.7–11.0 | 4.0 | 6.9 | 16.9 | 85.8 |

*Highest percentile of that day's cell total among all 2,440 season cell-days (Jun–Sep, 4 years).
Per-cell detail: `flood_event_rainfall_era5.csv`. These are ERA5-Land reanalysis values, not gauge observations; see limitations in WEATHER_METADATA.md.
