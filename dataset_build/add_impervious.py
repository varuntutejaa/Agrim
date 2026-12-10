"""Fill impervious_pct in flood_dataset.csv from Agrim's built-up map.

Source: data/landcover/builtup_frac_utm30.tif (Agrim pipeline/fetch_landcover.py,
built from ESA WorldCover 10 m). Value = mean built-up fraction of the 30 m cells
within 250 m of each location, as a percentage. Run with the Agrim venv active:
    python add_impervious.py
"""
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

TIF = "../data/landcover/builtup_frac_utm30.tif"
RADIUS_M = 250

d = pd.read_csv("flood_dataset.csv")
locs = d.drop_duplicates("location_id")[["location_id", "lat", "lon"]]
with rasterio.open(TIF) as src:
    to_map = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
    band = src.read(1, masked=True).astype("float64")
    vals = {}
    for _, r in locs.iterrows():
        x, y = to_map.transform(r.lon, r.lat)
        row, col = src.index(x, y)
        n = int(np.ceil(RADIUS_M / abs(src.res[0])))
        win = band[max(row - n, 0):row + n + 1, max(col - n, 0):col + n + 1]
        yy, xx = np.mgrid[-n:n + 1, -n:n + 1][:, :win.shape[0], :win.shape[1]]
        circle = (yy * src.res[1]) ** 2 + (xx * src.res[0]) ** 2 <= RADIUS_M ** 2
        sel = win[circle]
        vals[r.location_id] = round(100 * float(sel.mean()), 1) if sel.count() else np.nan
d["impervious_pct"] = d.location_id.map(vals)
d["impervious_source"] = "ESA WorldCover 10 m built-up share within 250 m (via Agrim builtup_frac_utm30.tif)"
d.to_csv("flood_dataset.csv", index=False)
print(pd.Series(vals).describe().round(1).to_string())
print("filled", d.impervious_pct.notna().mean().round(3), "of rows")
