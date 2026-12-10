# Gurugram flood dataset (public sources only)

## Files
- `flood_labels.csv`: 74 dated flood records from 2020 to 2026 at 41 locations,
  each with its source link and the exact words from the article.
  73 say the spot flooded, 1 says it stayed clear. Strength is strong or medium.
  The weak "traffic jam due to waterlogging" rows are excluded.
  **Status: checked against the articles by Claude. The team must still sign off.**
- `locations_all.csv`: 69 named locations: Agrim's 21 hotspots, 43 spots named
  in news, and 5 more found in the new flood records.
  Most have no coordinates yet. `--geocode` fills them in.
- `build_dataset.py`: builds the full 15-parameter table.

## Build (run where the internet isn't blocked, e.g. the Agrim repo)
    pip install pandas requests
    python build_dataset.py --locations locations_all.csv --labels flood_labels.csv \
        --geocode --from-year 2018 --to-year 2026 --out flood_dataset.csv

This writes about 76,000 rows (69 locations × 9 monsoons × 122 days) and
`locations_geocoded.csv`. Check every `auto_unchecked` coordinate on a map:
area names such as "Sector 14" land on the sector's centre.

## Honest limits
- `flood_occurred` is blank on about 99.9% of rows. Blank means no report, not dry.
- Only 1 "stayed clear" record exists. Treating blanks as dry is a choice you
  must state if you make it.
- News over-covers famous junctions, so quiet places look safer than they are.
- Rain comes from 9 km model cells, which flatten cloudbursts.

## Sources
Open-Meteo (ECMWF / ERA5 archive, historical forecasts, elevation), OpenStreetMap
Nominatim (© OpenStreetMap contributors, ODbL), ESA WorldCover (optional), and the
news articles linked in `flood_labels.csv`.
