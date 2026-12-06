# flood_ml_engine: hybrid waterlogging-risk engine for MCG hotspots, Gurugram

The engine has four parts:
- **Static vulnerability:** K-Means clusters plus an explainable 0–100 index.
- **Dynamic rainfall hazard:** IMERG V07 rainfall and ERA5-Land soil moisture, with an Isolation Forest anomaly model.
- **Combined risk engine:** warning levels and recommended municipal actions.
- **Historical replay:** for June–September 2023–2026.

> Scores are relative severity scales built from documented assumptions, **not probabilities of waterlogging**. No flood labels were generated.

**Quick start:**

```bash
pip install -r requirements.txt
python3 tests/smoke_test.py
python3 examples/run_inference_example.py
```

Then read **INTEGRATION.md**.

## Layout

| Folder | Contents |
|---|---|
| `models/` | Trained Isolation Forests: `isolation_forest_imerg.joblib` (primary) and `isolation_forest_era5.joblib` (comparison) |
| `config/` | Hazard model configs (features, thresholds, weights, anomaly reference quantiles), risk-engine config (warning matrix, actions), static-vulnerability config |
| `data/source/` | Official MCG PDF (2 June 2025) |
| `data/hotspots/` | Hotspot inventory at each stage: master → clean → enriched (geo features) → final → `hotspot_vulnerability.csv`, plus Earth Engine terrain and land-cover features |
| `data/mappings/` | Hotspot → ERA5 cell, hotspot → IMERG cell, hotspot → weather unit |
| `data/events/` | `historical_flood_events.csv` (219 sourced rows, 16 rainfall events) and ERA5 rainfall on those dates |
| `data/weather/era5/` | Validated hourly ERA5-Land series and rolling features (2023–2026, June–September plus lookback) |
| `data/weather/imerg/` | Validated half-hourly and hourly IMERG series, unit features, the 16-event window export |
| `src/flood_engine/` | **Integration code:** `inference.py` (`FloodRiskEngine`) and `service.py` (API handlers) |
| `src/api_example.py` | FastAPI wrapper |
| `src/pipeline/` | Every script that built the data and models, so the pipeline can be rebuilt (see the list below) |
| `src/gee/` | Earth Engine scripts: terrain and land cover, ERA5-Land, IMERG event check, IMERG full export, IMERG validation test |
| `examples/` | `run_inference_example.py`, which runs on real stored data |
| `tests/` | `smoke_test.py` |
| `results/` | Vulnerability clusters, sensitivity and figures; hazard results for both models; risk rankings and event-day results for both models; model comparison; IMERG event check; data-quality issue logs |
| `docs/` | Methodology and metadata for every phase |

**Pipeline scripts in `src/pipeline/`, by stage:**

| Stage | Scripts |
|---|---|
| Building the hotspot inventory | `build.py`, `clean.py`, `enrich.py`, `merge_gee.py`, `build_events.py` |
| Static vulnerability | `static_vulnerability.py` |
| Weather preprocessing | `weather_preprocess.py`, `imerg_preprocess.py`, `imerg_compare.py` |
| Hazard models | `rainfall_hazard_model.py`, `rainfall_hazard_model_imerg.py` |
| Risk and comparison | `risk_engine.py`, `compare_risk_models.py` |
| One-command IMERG rebuild | `run_imerg_pipeline.sh` |

All defaults resolve relative to this package. Nothing points to the original workspace.

## Data quality and uncertainty flags (where to find them)

| File | Flags |
|---|---|
| `data/hotspots/hotspots_clean.csv` | `flag_*`, `needs_review`, `review_notes` (missing, corrected or duplicated GPS; missing causes; vague names) |
| `data/hotspots/hotspots_enriched_final.csv` | `geo_coord_status`, `geo_extraction_status`, `geo_qc_notes` |
| `data/hotspots/hotspot_vulnerability.csv` | `vulnerability_status`, `rank_stability`, cause-unknown bounds |
| `data/weather/*/` | `qc_flag`, `obs_missing`, `image_status`, `data_flag` (including `imerg_provisional`) |
| Engine output | `uncertainty_flags`, and the `UNAVAILABLE` warning level |
| `results/data_quality/` | Issue logs from extraction and weather QC |

## Files
| Path | Size |
|---|---|
| `models/isolation_forest_era5.joblib` | 6.3 MB |
| `models/isolation_forest_imerg.joblib` | 5.8 MB |
| `config/hazard_model_era5_config.json` | 71 KB |
| `config/hazard_model_imerg_config.json` | 13 KB |
| `config/risk_engine_config.json` | 2 KB |
| `config/static_vulnerability_config.json` | 1 KB |
| `data/events/flood_event_rainfall_era5.csv` | 9 KB |
| `data/events/historical_flood_events.csv` | 106 KB |
| `data/hotspots/gee_features.csv` | 12 KB |
| `data/hotspots/hotspot_vulnerability.csv` | 123 KB |
| `data/hotspots/hotspots_clean.csv` | 46 KB |
| `data/hotspots/hotspots_enriched.csv` | 56 KB |
| `data/hotspots/hotspots_enriched_final.csv` | 78 KB |
| `data/hotspots/hotspots_master.csv` | 14 KB |
| `data/mappings/era5_hotspot_grid_mapping.csv` | 9 KB |
| `data/mappings/imerg_hotspot_cell_mapping.csv` | 10 KB |
| `data/mappings/weather_unit_mapping.csv` | 15 KB |
| `data/source/MCG_monsoon_preparedness_waterlogging_hotspots_2025.pdf` | 358 KB |
| `data/weather/era5/weather_features_grid.csv.gz` | 3.5 MB |
| `data/weather/era5/weather_grid_hourly_clean.csv.gz` | 1.1 MB |
| `data/weather/imerg/imerg_event_halfhourly_16_events.csv` | 1.7 MB |
| `data/weather/imerg/imerg_features_unit.csv.gz` | 4.3 MB |
| `data/weather/imerg/imerg_halfhourly_clean.csv.gz` | 1.8 MB |
| `data/weather/imerg/imerg_hourly_cell.csv.gz` | 310 KB |
| `src/api_example.py` | 2 KB |
| `src/flood_engine/__init__.py` | 0 KB |
| `src/flood_engine/inference.py` | 13 KB |
| `src/flood_engine/service.py` | 4 KB |
| `src/gee/gee_extract.js` | 12 KB |
| `src/gee/gee_imerg_event_extract.js` | 18 KB |
| `src/gee/gee_imerg_full_extract.js` | 6 KB |
| `src/gee/gee_weather_extract.js` | 18 KB |
| `src/gee/imerg_validation_test.js` | 3 KB |
| `src/pipeline/build.py` | 6 KB |
| `src/pipeline/build_events.py` | 30 KB |
| `src/pipeline/clean.py` | 10 KB |
| `src/pipeline/compare_risk_models.py` | 2 KB |
| `src/pipeline/enrich.py` | 9 KB |
| `src/pipeline/imerg_compare.py` | 11 KB |
| `src/pipeline/imerg_preprocess.py` | 12 KB |
| `src/pipeline/merge_gee.py` | 5 KB |
| `src/pipeline/rainfall_hazard_model.py` | 16 KB |
| `src/pipeline/rainfall_hazard_model_imerg.py` | 12 KB |
| `src/pipeline/risk_engine.py` | 14 KB |
| `src/pipeline/run_imerg_pipeline.sh` | 1 KB |
| `src/pipeline/static_vulnerability.py` | 31 KB |
| `src/pipeline/weather_preprocess.py` | 20 KB |
| `examples/run_inference_example.py` | 5 KB |
| `tests/smoke_test.py` | 2 KB |
| `results/data_quality/hotspots_data_issues.csv` | 6 KB |
| `results/data_quality/weather_qc_issues.csv` | 99 KB |
| `results/geo/geo_feature_stats.csv` | 1 KB |
| `results/hazard_era5/daily_hazard_citywide.csv` | 34 KB |
| `results/hazard_era5/figures/hazard_2026_daily.png` | 65 KB |
| `results/hazard_era5/flood_event_hazard_comparison.csv` | 2 KB |
| `results/hazard_era5/hazard_response_checks.csv` | 0 KB |
| `results/hazard_era5/hazard_run_summary.json` | 0 KB |
| `results/hazard_era5/hazard_scores_grid.csv.gz` | 4.9 MB |
| `results/hazard_era5/hazard_weight_sensitivity.csv` | 0 KB |
| `results/hazard_era5/isolation_forest_sensitivity.csv` | 1 KB |
| `results/hazard_era5/top_hazard_days_2026.csv` | 2 KB |
| `results/hazard_imerg/daily_hazard_citywide_imerg_vs_era5.csv` | 38 KB |
| `results/hazard_imerg/hazard_model_comparison_16_dates.csv` | 4 KB |
| `results/hazard_imerg/hazard_response_checks.csv` | 0 KB |
| `results/hazard_imerg/hazard_run_summary.json` | 1 KB |
| `results/hazard_imerg/hazard_scores_unit.csv.gz` | 7.5 MB |
| `results/hazard_imerg/isolation_forest_sensitivity.csv` | 1 KB |
| `results/imerg_event_check/imerg_era5_lag_correlation.csv` | 0 KB |
| `results/imerg_event_check/imerg_timing_check.csv` | 1 KB |
| `results/imerg_event_check/imerg_validation_report.md` | 11 KB |
| `results/imerg_event_check/imerg_vs_era5_event_cells.csv` | 9 KB |
| `results/imerg_event_check/imerg_vs_era5_event_summary.csv` | 4 KB |
| `results/model_comparison/event_day_warnings_era5_vs_imerg.csv` | 1 KB |
| `results/model_comparison/hazard_2026_era5_vs_imerg.png` | 85 KB |
| `results/model_comparison/hotspot_rankings_era5_vs_imerg.csv` | 10 KB |
| `results/risk_era5/event_day_risk.csv` | 186 KB |
| `results/risk_era5/event_day_warning_summary.csv` | 1 KB |
| `results/risk_era5/hotspot_risk_hourly.csv.gz` | 9.7 MB |
| `results/risk_era5/hotspot_risk_rankings.csv` | 125 KB |
| `results/risk_era5/risk_run_summary.json` | 3 KB |
| `results/risk_imerg/event_day_risk.csv` | 186 KB |
| `results/risk_imerg/event_day_warning_summary.csv` | 1 KB |
| `results/risk_imerg/hotspot_risk_hourly.csv.gz` | 8.4 MB |
| `results/risk_imerg/hotspot_risk_rankings.csv` | 126 KB |
| `results/risk_imerg/risk_run_summary.json` | 3 KB |
| `results/vulnerability/cluster_profiles.csv` | 1 KB |
| `results/vulnerability/cluster_selection.csv` | 0 KB |
| `results/vulnerability/figures/01_k_selection.png` | 103 KB |
| `results/vulnerability/figures/02_clusters_pca.png` | 70 KB |
| `results/vulnerability/figures/03_clusters_map.png` | 66 KB |
| `results/vulnerability/figures/04_cluster_profiles.png` | 55 KB |
| `results/vulnerability/figures/05_feature_distributions.png` | 131 KB |
| `results/vulnerability/figures/06_index_ranked.png` | 66 KB |
| `results/vulnerability/figures/07_rank_uncertainty.png` | 59 KB |
| `results/vulnerability/figures/08_weight_sensitivity.png` | 98 KB |
| `results/vulnerability/figures/09_index_map.png` | 94 KB |
| `results/vulnerability/figures/10_top25_contributions.png` | 177 KB |
| `results/vulnerability/vulnerability_run_summary.json` | 1 KB |
| `results/vulnerability/vulnerability_sensitivity.csv` | 1 KB |
| `docs/FEATURE_METADATA.md` | 11 KB |
| `docs/FLOOD_EVENTS_README.md` | 5 KB |
| `docs/HAZARD_RISK_METHODOLOGY.md` | 15 KB |
| `docs/IMERG_EVENT_VALIDATION_REPORT.md` | 11 KB |
| `docs/IMERG_PIPELINE_AND_RESULTS.md` | 12 KB |
| `docs/IMERG_PREPROCESS_REPORT.md` | 4 KB |
| `docs/STATIC_VULNERABILITY_METHODOLOGY.md` | 15 KB |
| `docs/WEATHER_METADATA.md` | 11 KB |
| `docs/WEATHER_QC_REPORT.md` | 6 KB |