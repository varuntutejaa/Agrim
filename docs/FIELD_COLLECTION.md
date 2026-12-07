# Field Data Collection

MCG officers and administrators can open **Field Data Collection** beside **MCG desk**. The permission is checked on every request, including photo, audit, sheet and training export requests. The register stores real inspections independently of field reports, community posts and storm replay.

The staff login page also opens a private practice workspace using the public demo credentials. Each demo sign-in has separate inspections, audit history, photos and labelled exports. The demo uses the same hotspot and weather evidence as the official register. Practice exports are marked as demo files, and official imports reject practice monitoring sheets.

## Data and availability

| Source | Coverage and use |
| --- | --- |
| MCG hotspot inventory | The 155 engine locations are searchable. Locations without usable GPS stay selectable by name or ID. Weather and terrain derived from unverified locations are left blank where the engine has no mapping. |
| Terrain and drainage | SRTM elevation, ESA WorldCover, MCG's documented drainage issues, and Agrim's static vulnerability and K-means tables. Coverage varies by location. |
| IMD gauges | Bundled, gridded daily totals, ending at 08:30 IST. Agrim has no hourly ground-gauge feed for these hotspots. The daily reading appears separately from the rolling hourly estimates. |
| NASA IMERG V07 | Bundled historical data is available on covered dates. Scheduled backfill needs an Earth Engine service account and an enabled Earth Engine Cloud project. A complete hour requires two half-hour estimates. The register preserves provisional status. Earth Engine reports that V07 has no permanent products beyond September 2025. |
| ERA5-Land and ERA5 | The bundled historical archive includes hourly ERA5-Land rain and soil. The scheduled Open-Meteo archive supplies ERA5-Land soil moisture and separate ERA5 precipitation. Published records can arrive several days later and remain gridded estimates. |
| Advance forecasts | Each successfully archived scheduled run keeps Agrim's retrieval time, hourly valid times, model inputs, scores, and warning windows. The existing Open-Meteo endpoint does not provide each upstream model's initialization time. That field remains empty. Advance runs from before archiving began cannot be reconstructed from historical reanalysis or the simulator. |
| Historical Agrim scores | Covered IMERG dates can show a retrospective anomaly percentile, hazard score, risk score and replayed band. Those values are not previously issued warnings. |

## Scheduled collection

The existing **Forecast** GitHub Actions workflow keeps the current forecast for the live site and archives every successful scheduled run. The daily backfill retries recent hours and rotates through older inspection dates. Supply `AGRIM_EE_SERVICE_ACCOUNT_JSON` as a GitHub Actions secret for IMERG backfill. If its credentials require a different project, also set the `AGRIM_EE_PROJECT` repository variable. The workflow can run without Earth Engine and continue the separate ERA5 backfill. Validate the credentialed IMERG request before production deployment.

## Export and verification

- In the daily Excel workbook, editable columns are unlocked and a second sheet is included for repeat visits. Model scores and warnings are hidden by default in Excel and appear toward the right of the CSV. The automated columns describe the sheet's reference time. On import, the server validates and saves only the manual fields, then matches weather to each recorded observation time. Photos can be added later in Agrim.
- Daily counts count hotspots with at least one verified observation of each kind. A hotspot that flooded and cleared on the same day may appear in both the flooded and verified non-flooded counts.
- The labelled export has one row per inspection. Physically verified Flooded is `1`, physically verified Not flooded is `0`, and missed inspections have a blank target. Edits preserve prior revisions and their actors.
- `advance_` columns use archived runs retrieved before the valid hour began and before a known flood onset. `retrospective_` values are for later analysis, `context_static_` values describe the current inventory, and `outcome_` includes conditions and interventions recorded at the inspection. A model trained for advance prediction needs an explicit feature list and independent validation across rain events and locations. The readiness view never trains or deploys a model.

Sources: [NASA IMERG V07 on Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/NASA_GPM_L3_IMERG_V07), [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), [Agrim data sources](SOURCES.md).
