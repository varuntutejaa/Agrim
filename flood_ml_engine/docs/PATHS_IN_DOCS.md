# Where the files named in these documents live in this package

The methodology documents were written during development and use the working-folder names from then. They map to this package as follows.

| Name used in the docs | Location in this package |
|---|---|
| `hotspots_*.csv`, `hotspot_vulnerability.csv`, `gee_features.csv` | `data/hotspots/` |
| `hotspots_data_issues.csv`, `weather_qc_issues.csv` | `results/data_quality/` |
| `historical_flood_events.csv`, `flood_event_rainfall_era5.csv` | `data/events/` |
| `era5_v2/hotspot_grid_mapping.csv` | `data/mappings/era5_hotspot_grid_mapping.csv` |
| `imerg_hotspot_cell_mapping.csv` | `data/mappings/imerg_hotspot_cell_mapping.csv` |
| `imerg_features/weather_unit_mapping.csv` | `data/mappings/weather_unit_mapping.csv` |
| `weather_out_v2/weather_grid_hourly_clean.csv`, `weather_features_grid.csv` | `data/weather/era5/*.csv.gz` |
| `imerg_features/imerg_*` | `data/weather/imerg/` |
| `cluster_*.csv`, `vulnerability_*`, `figures/0*.png` | `results/vulnerability/` |
| `hazard_out/*` | `results/hazard_era5/` (model: `models/isolation_forest_era5.joblib`; config: `config/hazard_model_era5_config.json`) |
| `hazard_out_imerg/*` | `results/hazard_imerg/` (model: `models/isolation_forest_imerg.joblib`; config: `config/hazard_model_imerg_config.json`) |
| `risk_out/*` | `results/risk_era5/` |
| `risk_out_imerg/*` | `results/risk_imerg/` |
| `model_comparison/*` | `results/model_comparison/` |
| `imerg_out/*` | `results/imerg_event_check/` |
| `*.py`, `*.sh` | `src/pipeline/` |
| `*.js` | `src/gee/` |
