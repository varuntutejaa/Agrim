# IMERG V07 event-window validation

- Rows: 11,520; events: 16; IMERG cells: 5
- Interval length (min): [30.0] (expect [30.0])
- Start minutes present: [0, 30] (expect [0, 30])
- time_ms vs start_utc mismatches: 0
- Duplicate rows: 0
- Null rates: 0; negative: 0; > 250.0 mm/h: 0
- Rate distribution (mm/h): median 0.00, 99th pct 9.41, max 22.23
- Event windows with < 144 half-hours (availability gaps, e.g. Final-run latency): 0 of 80
- precip_mm_30min == 0.5 x rate: max abs diff 1.78e-15
- Image status counts (provisional vs permanent): {'permanent': 6480, 'provisional': 5040}
  per event: R2023-07-04: permanent; R2023-07-09: permanent; R2024-06-28: permanent; R2024-08-11: permanent; R2024-09-04: permanent; R2024-09-06: permanent; R2025-07-09: permanent; R2025-07-31: permanent; R2025-09-01: permanent; R2026-07-07: provisional; R2026-07-28: provisional; R2026-08-04: provisional; R2026-08-07: provisional; R2026-08-24: provisional; R2026-08-25: provisional; R2026-09-05: provisional

### IMERG cell -> ERA5-Land cell (majority of contained hotspots)
                         era5_cell  share_hotspots_in_era5_cell  n_hotspots
imerg_cell_id                                                              
I_614.50_2570.50  G_615.50_2571.50                         0.57           7
I_615.50_2569.50  G_615.50_2570.50                         0.82          11
I_615.50_2570.50  G_615.50_2570.50                         0.47          97
I_615.50_2571.50  G_616.50_2571.50                         0.75           4
I_616.50_2570.50  G_616.50_2571.50                         0.83          12

### Hourly IMERG vs ERA5 correlation by lag (positive = IMERG shifted later)
 lag_hours_imerg_shifted    n  pearson  spearman
                      -3 5520    0.030     0.205
                      -2 5600    0.044     0.226
                      -1 5680    0.062     0.241
                       0 5680    0.098     0.243
                       1 5680    0.107     0.243
                       2 5600    0.129     0.225
                       3 5520    0.137     0.193

### Event-day comparison (IST day; range across cells)
rain_event_id event_date_ist  cells  complete_cells  imerg_day_min  imerg_day_max  era5_day_min  era5_day_max  imerg_max_30min_rate  imerg_max_1h  era5_max_1h  imerg_max_3h  era5_max_3h  imerg_to_era5_day_ratio                            city_rainfall_reported                                                                                     event_time_if_available  reported_first_mm_value
  R2023-07-04     2023-07-04      5               5            7.6           16.0           0.1           0.2                  10.3           8.5          0.0          15.5          0.1                    106.5                                   65 mm (Tribune)                                                                                                         NaN                     65.0
  R2023-07-09     2023-07-09      5               5           27.5           40.2          18.3          23.8                  17.7          12.0          3.8          25.7          7.8                      1.7 71 mm Gurugram city 06:00-08:00; Wazirabad 149 mm                              06:00-08:00 IST (city gauge window) [city-level timing, not location-specific]                     71.0
  R2024-06-28     2024-06-28      5               5           17.1           25.8           9.2          16.6                   8.3           8.2          4.4          20.7         10.1                      1.6            30 mm Gurugram, 82 mm Sohna till 07:30                                                rain to 07:30 IST [city-level timing, not location-specific]                     30.0
  R2024-08-11     2024-08-11      5               5           40.7           51.2          25.2          32.6                   8.4           8.4          5.1          23.6         13.1                      1.6     53 mm city till 08:30; >200 mm Wazirabad area                                           overnight to 08:30 IST [city-level timing, not location-specific]                     53.0
  R2024-09-04     2024-09-04      5               5           45.2           59.9           7.4           8.5                  21.4          19.6          2.9          43.0          5.0                      7.1                                        not stated                                                                                                         NaN                      NaN
  R2024-09-06     2024-09-06      5               5            1.2            4.2           8.9          12.4                   4.5           2.6          5.2           3.3          7.6                      0.3                            28 mm city 05:00-10:00                      from ~06:45 IST for ~3 h; gauge 05:00-10:00 [city-level timing, not location-specific]                     28.0
  R2025-07-09     2025-07-09      5               5           34.0           56.0          10.7          12.2                  17.8          14.1          3.4          37.3          7.3                      4.6                133 mm in 12 h; 103 mm 19:30-21:00 19:30-21:00 IST intense spell (103 mm); 19:00-07:00 total 133 mm [city-level timing, not location-specific]                    133.0
  R2025-07-31     2025-07-31      5               5           28.6           34.5          30.5          33.9                   6.3           5.6          9.8          15.6         21.0                      1.0                66 mm city; 122 mm Kadipur/Harsaru                                                                                                         NaN                     66.0
  R2025-09-01     2025-09-01      5               5           18.3           22.5          32.8          36.2                  11.2           9.4          8.9          17.3         13.8                      0.6                       >100 mm till Monday evening                                           through Monday evening [city-level timing, not location-specific]                    100.0
  R2026-07-07     2026-07-07      5               5           25.1           33.9           0.9           4.8                  14.0          11.8          2.0          23.7          4.0                      7.1                                            ~82 mm                         afternoon; NH-48 cave-in 15:00-16:00 IST [city-level timing, not location-specific]                     82.0
  R2026-07-28     2026-07-28      5               5           12.9           44.6          18.6          21.0                  16.8          15.5          5.9          39.9         10.3                      2.1                                  35 mm in ~40 min                                         afternoon, ~40 min burst [city-level timing, not location-specific]                     35.0
  R2026-08-04     2026-08-04      5               5           20.0           33.2          23.3          27.2                   6.9           6.6          5.1          16.3         13.7                      1.2                         not stated (~1 h of rain)           late afternoon, ~16:00 IST (approx., from linked post) [city-level timing, not location-specific]                      NaN
  R2026-08-07     2026-08-07      5               5           36.1           53.1          37.4          43.1                   9.8           9.7          9.1          23.6         17.6                      1.2                                            ~97 mm                                                                                                         NaN                     97.0
  R2026-08-24     2026-08-24      5               5            9.9           21.7           1.2           2.5                   7.8           5.7          1.6          14.6          1.9                      8.7                                        not stated                                                                                                         NaN                      NaN
  R2026-08-25     2026-08-25      5               5           15.8           35.8           1.5           1.9                   7.0           6.1          0.9          14.9          1.2                     18.9                                  ~70 mm in 35 min                                        evening; 70 mm in ~35 min [city-level timing, not location-specific]                     70.0
  R2026-09-05     2026-09-05      5               5            9.8           22.3           6.7           8.5                  12.3           8.0          2.9          16.3          5.8                      2.6                                ~36 mm in one hour                                         afternoon; ~1 h downpour [city-level timing, not location-specific]                     36.0

Decision guide (not automatic): proceed to a full 4-year IMERG extraction only if IMERG is complete for the
event windows AND it captures intense short spells that ERA5-Land misses (e.g. 9 Jul 2025, 25 Aug 2026),
with plausible timing relative to reports. Otherwise keep ERA5-Land and document the limitation.

## Findings (central-city IMERG cell I_615.50_2570.50 for timing; all cells for totals)

- Completeness: 80/80 event-cell windows have all 144 half-hours; 0 nulls; mm_30min == 0.5 x rate.
- Status: 2023-2025 events are 'permanent' (Final run); all 7 events in 2026 are 'provisional' (not yet gauge-calibrated).
  2026 values may change when the Final run is published, so re-extract them then.
- Detection: event-day max cell total >= 10 mm on 15/16 dates for IMERG vs 10/16 for ERA5-Land.
  IMERG > ERA5 on 14/16 dates. IMERG catches ERA5's misses (4 Jul 2023 16 vs 0.2 mm;
  7 Jul 2026 34 vs 5; 9 Jul 2025 56 vs 12; 24-25 Aug 2026 22-36 vs 2-3) but misses 6 Sep 2024 (4 vs 12 mm).
- Intensity: neither product reaches reported intensities. Max IMERG 30-min rate over all 16 windows = 21.4 mm/h
  (max 1 h 19.6 mm) vs reports such as 103 mm in 90 min (9 Jul 2025) or 70 mm in 35 min (25 Aug 2026).
  Both are ~10 km area averages; a single-gauge or point report of a convective cell will always be far higher.
- Timing: see imerg_timing_check.csv. IMERG matches reported timing on 9 Jul 2025 (onset 19:00-19:30), 7 Jul 2026 and 4 Aug 2026,
  where ERA5's peak was hours off (23:30, 01:30, 01:30).
- Hourly agreement IMERG vs ERA5 is weak at every lag (Pearson 0.03-0.14, Spearman 0.19-0.24); the lag scan cannot settle
  ERA5's timestamp convention, which only matters at the 1 h scale because the hazard model already lags ERA5 by 1 h.

## Recommendation
Proceed to a full 2023-2026 IMERG extraction (same v2 script logic, all season hours, ~5 cells x 23,400 half-hours/yr),
then use IMERG for the intensity/occurrence components and keep ERA5-Land soil moisture for antecedent wetness.
Hazard thresholds must be re-derived in IMERG units (do not reuse ERA5 thresholds), and 2026 provisional data should be
replaced by Final-run data when available. Neither source supports absolute mm/h warning thresholds matching reports.
