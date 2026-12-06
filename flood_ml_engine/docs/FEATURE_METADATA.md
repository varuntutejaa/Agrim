# hotspots_enriched.csv: feature metadata

**Input file:** `hotspots_clean.csv`, built from the MCG PDF *Monsoon Preparedness – Waterlogging Hotspot Identification and Point of Contacts* (published 2 June 2025).
**Pipeline:** `enrich.py` runs locally (with local raster tiles, or merging Earth Engine output), and `gee_extract.js` runs in Google Earth Engine.
**Size:** 155 rows and 47 columns. All original columns, review flags and `hotspot_id`s are kept unchanged.

---

## 1. Extraction status (6 Dec 2026 run)

| Status | Rows | Meaning |
|---|---|---|
| `pending_raster_data` | 131 | The coordinates are usable, but the raster data wasn't available in this run. The six geospatial columns are left empty. |
| `excluded_uncertain_coords` | 22 | The coordinates were typo-corrected, copied from another hotspot, given as more than one point, or came from a merged PDF cell. These rows stay excluded until the coordinates are verified. |
| `excluded_missing_coords` | 2 | #18 and #76 have no usable GPS point. |

**Why the geospatial columns are empty:** the compute workspace has no route to the data. Earth Engine, the AWS Open Data copies of SRTM and WorldCover, and public elevation APIs all returned HTTP 403, and no GIS packages can be installed. Under the no-fabrication rule, these features are left blank rather than estimated.

**How to fill them with real values:** choose either route. Both produce the same six columns.

- **A. Google Earth Engine (recommended)**
  1. Run `gee_extract.js` in the Earth Engine Code Editor.
  2. Export `gee_features.csv`.
  3. Run `python3 enrich.py hotspots_clean.csv hotspots_enriched.csv --gee gee_features.csv`
- **B. Local tiles**
  1. Put these files in a folder:
     - `N28E076.hgt` and `N28E077.hgt` (SRTM GL1, from NASA Earthdata or OpenTopography)
     - `ESA_WorldCover_10m_2021_v200_N27E075_Map.tif` (from esa-worldcover.org)
  2. Run `python3 enrich.py hotspots_clean.csv hotspots_enriched.csv --rasters <folder>`

The local slope routine was checked against a synthetic surface with a known slope. The mean computed slope was 5.713°, against the true 5.711°.

### Coordinates excluded until verified (24)

| Reason | hotspot_id |
|---|---|
| Missing | 18, 76 |
| Typo-corrected | 5, 52, 53, 54, 85, 86, 122, 142, 152 |
| Copied from another hotspot (identical point, different name) | 4, 5, 7, 8, 53, 54, 95, 96, 120, 122, 143, 149, 150, 151 |
| More than one point given in the source | 41, 48 |
| Merged PDF cell | 79, 96 |

Some IDs appear under more than one reason. Each row's `geo_coord_status` column gives its full reason.

---

### Merge of the Earth Engine output (6 Dec 2026), which produced `hotspots_enriched_final.csv`

- **Inputs:** `gee_features.csv` has 131 rows, and none have a duplicate `hotspot_id` or a missing value. Its IDs exactly match the 131 eligible hotspots: none are missing, none are extra, and none are absent from the master file.
- **Validation:**
  - `builtup_pct_250m` and `vegetation_pct_250m` are all within 0–100, and their sum is never above 100.
  - Elevations are 211–255 m and slopes 0–17.6°, all within plausible ranges.
  - `relative_elev_m` equals `elevation_m − mean_elev_250m` to within 6×10⁻¹⁴ in every row.
- **Result:** 131 rows have `extracted`, 22 have `excluded_uncertain_coords` and 2 have `excluded_missing_coords`. The 24 excluded rows were not filled.
- **Unused columns:** `srtm_pixels_250m` and `worldcover_pixels_250m` stay empty because the Earth Engine route doesn't produce pixel counts.
- **Review notes:** a new column, `geo_qc_notes`, flags values that need a closer look. No values were changed.
  - #114 Court road: slope 17.6° and relative elevation −14.7 m. This is probably a surface-model artefact from a building or flyover edge.
  - #12: relative elevation −10.2 m.
  - #88, #90 and #138: slope 0.0°, meaning flat to within the 1 m resolution of the DEM.
  - #21, 61, 78, 81, 82 and 83: less than 25% built-up, so these are peri-urban sites.
  - #125/#141 and #129/#130: identical features, because each pair has the same coordinates in the source.
- **Summary statistics** for the six features are in `geo_feature_stats.csv`.

## 2. Cause indicator columns (all filled)

The six `cause_*` columns come from `cause_category`, which keyword rules in `clean.py` derived from the MCG "Cause Analysis" text. A row can have more than one cause, so these are multi-hot columns (0 or 1).

| Column | Rows = 1 | Rule (case-insensitive keywords in the cleaned cause text) |
|---|---|---|
| `cause_low_lying` | 110 | low lying, road level, deeper than, level is low, uneven |
| `cause_silted_drain` | 37 | silt, de-silt, cleaning |
| `cause_drain_blockage` | 8 | block, hurdle, telecom |
| `cause_no_drainage` | 6 | no master / storm / sewer drain, no provision, non-functional |
| `cause_gmda_drain_overflow` | 4 | GMDA line or bandh overflow or backflow |
| `cause_external_runoff` | 7 | runoff, "water comes from", accumulates to this point, green belt |
| `cause_unknown` | 21 | The source only gives the severity labels "Critical point" or "Normal point" (wards 27, 31, 35 and 36). All six cause columns are 0 for these rows. |

**Limitation:** these indicators show what MCG engineers wrote, not an independent diagnosis. "Low lying" is the default wording in several wards, so it is probably over-represented.

---

## 3. Geospatial features

| Column | Source | Native resolution | Data year |
|---|---|---|---|
| `elevation_m` | NASA SRTM GL1 v3 (`USGS/SRTMGL1_003`), void-filled | 1 arc-second (≈ 30.9 m N–S and ≈ 27.2 m E–W at 28.4°N) | Radar acquired 11–22 Feb 2000 |
| `slope_deg` | Derived from the same DEM | 30 m | 2000 |
| `mean_elev_250m` | Same DEM | 30 m, averaged within 250 m (about 235 pixels) | 2000 |
| `relative_elev_m` | Same DEM | 30 m vs 250 m | 2000 |
| `builtup_pct_250m` | ESA WorldCover v200 (`ESA/WorldCover/v200`) | 10 m, within 250 m (about 1,960 pixels) | Sentinel-1 and Sentinel-2 imagery from 2021 |
| `vegetation_pct_250m` | Same | 10 m | 2021 |
| `srtm_pixels_250m`, `worldcover_pixels_250m` | Number of valid pixels used for each buffer statistic (local route only) | – | – |

### How each feature is calculated

- **`elevation_m`:** the DEM value of the pixel nearest to the hotspot coordinate. No interpolation is applied.
- **`slope_deg`:**
  - Local route: Horn (1981) 3×3 finite difference. Pixel spacing is converted to metres using the cosine of the latitude.
  - Earth Engine route: `ee.Terrain.slope`, which uses the 4-connected neighbours.

  The two routes can differ by a fraction of a degree.
- **`mean_elev_250m`:** the mean of DEM pixels within 250 m of the point.
  - Local route: pixels whose centre falls inside the circle.
  - Earth Engine route: `reduceRegions` with a mean reducer, which weights edge pixels by the fraction inside the circle.
- **`relative_elev_m`:** `elevation_m − mean_elev_250m`. A negative value means the hotspot sits lower than its surroundings, which is the local-depression signal relevant to waterlogging.
- **`builtup_pct_250m`:** the percentage of valid WorldCover pixels within 250 m that are class 50 (Built-up). No-data pixels (class 0) are left out of the denominator.
- **`vegetation_pct_250m`:** the percentage of valid pixels in the vegetation classes:
  - 10 Tree cover
  - 20 Shrubland
  - 30 Grassland
  - 40 Cropland
  - 90 Herbaceous wetland
  - 95 Mangroves
  - 100 Moss and lichen

  Cropland is counted as vegetation. Bare ground (60), water (80) and snow (70) are neither built-up nor vegetation, so built-up plus vegetation can be less than 100.

### Limitations

1. **The terrain data is 25 years older than the inventory.** SRTM dates from February 2000. Gurugram has since been heavily urbanized, with new sectors, flyovers, underpasses and raised roads. Present-day ground levels can differ from SRTM by several metres, especially in sectors built after 2000.
2. **SRTM is a surface model, not bare earth.** The C-band radar records the tops of buildings and trees. In dense built-up areas, `elevation_m` and `relative_elev_m` partly measure building height rather than ground level.
3. **The vertical error is large compared with the signal.**
   - The SRTM absolute accuracy specification is ≤ 16 m (90% linear error), and typical errors in South Asia are about 5–10 m.
   - Elevations are stored as whole metres. In flat Gurugram terrain, changes of 1 m or less are lost. On a synthetic 1% slope, a single 3×3 slope reading came out at 1.05° against the true 0.57°.

   So treat `slope_deg` below about 2° as noise, and `relative_elev_m` within ±2 m as "no clear depression".
4. **The scale doesn't match the hotspots.** Waterlogging here usually happens at road level, in a gali, underpass or market road, on features narrower than one 30 m pixel. The DEM can't resolve kerb heights or drain inverts.
5. **WorldCover is from 2021, not 2025.** Its reported overall accuracy is about 77% globally. Built-up areas are mapped reliably, but cropland, grassland and bare ground are often confused on the urban fringe.
6. **The coordinates themselves are unverified.** They come from a PDF with known typos. Even "usable" coordinates could be off by tens of metres, which is as large as one SRTM pixel. Field GPS verification would add more value than any extra raster detail.

---

## 4. Why there are 155 rows instead of 153

The MCG headline figure of "153 hotspots" is the last serial number (Sr. No.) in the PDF table, not a count of rows. The table itself doesn't run cleanly from 1 to 153:

| Effect | Row change | Evidence in the PDF |
|---|---|---|
| Sr. No. 121 is skipped | −1 | The sequence on page 5 goes 120 → 122 |
| Sr. No. 117 (ward 29) covers 2 locations in one merged cell: Firoj Gandhi Colony and Beri wala Bagh, Shivaji Nagar | +1 → ID 154 | Page 5 |
| Sr. No. 124 (ward 32) covers 3 locations: Krishna Colony Gali 9, Kataria Market Sector 7 Extension, and New Colony near Gaba Kothi | +2 → IDs 155 and 156 | Page 5 |
| **Result** | 153 − 1 + 1 + 2 = **155 location rows** | |

Several of the 155 rows are probably not distinct places:

- **78 and 79** share one merged location cell, so they are likely the same hotspot with two sanitation supervisors assigned.
- **129 and 130** have the same name and coordinates. Only the cause text differs.
- **125 and 141** are both "Gali No. 17, Surat Nagar Phase-I" with the same coordinates.

Removing these 3 repeats leaves **152 unique locations**. As a compromise, the master file keeps all 155 rows so that each one can be traced back to the PDF. Deduplication is a modelling decision and should be recorded through `duplicate_group` rather than by deleting rows. To make an exact 153-row match with MCG, the intended treatment of Sr. No. 117, 121 and 124 would need to be confirmed with MCG.
