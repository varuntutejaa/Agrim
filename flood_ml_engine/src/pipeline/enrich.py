"""
Feature engineering + geospatial enrichment for MCG waterlogging hotspots.

Usage:
    python3 enrich.py hotspots_clean.csv hotspots_enriched.csv [--rasters DIR] [--gee gee_features.csv]

Raster sources (either route gives the same six features):
  A) Local tiles in DIR:
       N28E076.hgt[.gz], N28E077.hgt[.gz]               NASA SRTM GL1 v3, 1 arc-second
       ESA_WorldCover_10m_2021_v200_N27E075_Map.tif      ESA WorldCover v200 (2021), 10 m
  B) CSV exported by gee_extract.js (Google Earth Engine), merged on hotspot_id.
If neither is given, the six geospatial columns stay empty with status
'pending_raster_data'. Nothing is estimated or interpolated.
"""
import argparse, gzip, math, os, sys
import numpy as np
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


CAUSES = ["low_lying", "silted_drain", "drain_blockage", "no_drainage",
          "gmda_drain_overflow", "external_runoff"]
GEO_COLS = ["elevation_m", "slope_deg", "mean_elev_250m", "relative_elev_m",
            "builtup_pct_250m", "vegetation_pct_250m"]
RADIUS_M = 250.0
WC_BUILT = {50}
WC_VEG = {10, 20, 30, 40, 90, 95, 100}   # tree, shrub, grass, cropland, herb. wetland, mangrove, moss/lichen
WC_NODATA = 0


def coord_status(r):
    if r.flag_missing_gps:
        return "missing"
    reasons = []
    if r.flag_gps_corrected: reasons.append("typo-corrected")
    if r.flag_gps_multi_point: reasons.append("multiple points in source")
    if r.flag_duplicate_coords: reasons.append("coordinates copied from another hotspot")
    if r.flag_merged_cell: reasons.append("merged PDF cell")
    return "uncertain: " + "; ".join(reasons) if reasons else "usable"


# ---------------- SRTM ----------------
def load_hgt(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rb") as fh:
        a = np.frombuffer(fh.read(), dtype=">i2")
    n = int(round(math.sqrt(a.size)))
    a = a.reshape(n, n).astype(np.float64)
    a[a == -32768] = np.nan
    return a, n - 1  # samples per degree


def srtm_tiles(dirpath):
    tiles = {}
    for f in os.listdir(dirpath):
        b = f.split(".")[0].upper()
        if f.lower().endswith((".hgt", ".hgt.gz")) and b[0] in "NS" and "E" in b:
            lat0 = int(b[1:3]) * (1 if b[0] == "N" else -1)
            lon0 = int(b[4:7])
            tiles[(lat0, lon0)] = os.path.join(dirpath, f)
    return tiles


class SRTM:
    def __init__(self, tiles):
        self.paths, self.cache = tiles, {}

    def _tile(self, lat, lon):
        key = (math.floor(lat), math.floor(lon))
        if key not in self.paths:
            return None
        if key not in self.cache:
            self.cache[key] = load_hgt(self.paths[key])
        return key, self.cache[key]

    def window(self, lat, lon, half):
        """Return (array, row_c, col_c, n) for a (2*half+1)^2 window around the nearest pixel."""
        t = self._tile(lat, lon)
        if t is None:
            return None
        (lat0, lon0), (a, n) = t
        r = int(round((lat0 + 1 - lat) * n)); c = int(round((lon - lon0) * n))
        if r - half < 0 or c - half < 0 or r + half >= a.shape[0] or c + half >= a.shape[1]:
            return None  # crosses a tile edge; not the case for Gurugram points
        return a[r - half:r + half + 1, c - half:c + half + 1], half, half, n

    def features(self, lat, lon):
        half = int(math.ceil(RADIUS_M / 30.0)) + 2
        w = self.window(lat, lon, half)
        if w is None:
            return None
        a, rc, cc, n = w
        dy = 111320.0 / n                                   # m per pixel (N-S)
        dx = 111320.0 * math.cos(math.radians(lat)) / n     # m per pixel (E-W)
        elev = a[rc, cc]
        # Horn (1981) 3x3 slope
        z = a[rc - 1:rc + 2, cc - 1:cc + 2]
        if np.isnan(z).any():
            slope = np.nan
        else:
            dzdx = ((z[0, 2] + 2 * z[1, 2] + z[2, 2]) - (z[0, 0] + 2 * z[1, 0] + z[2, 0])) / (8 * dx)
            dzdy = ((z[2, 0] + 2 * z[2, 1] + z[2, 2]) - (z[0, 0] + 2 * z[0, 1] + z[0, 2])) / (8 * dy)
            slope = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
        yy, xx = np.mgrid[-half:half + 1, -half:half + 1]
        inside = (yy * dy) ** 2 + (xx * dx) ** 2 <= RADIUS_M ** 2
        vals = a[inside]
        mean = np.nanmean(vals) if np.isfinite(vals).any() else np.nan
        return dict(elevation_m=elev, slope_deg=slope, mean_elev_250m=mean,
                    relative_elev_m=elev - mean, srtm_pixels_250m=int(np.isfinite(vals).sum()))


# ---------------- WorldCover ----------------
class WorldCover:
    def __init__(self, path):
        import tifffile
        with tifffile.TiffFile(path) as tf:
            page = tf.pages[0]
            self.a = page.asarray()
            sc = page.tags["ModelPixelScaleTag"].value
            tp = page.tags["ModelTiepointTag"].value
        self.res_x, self.res_y = sc[0], sc[1]
        self.lon0, self.lat0 = tp[3], tp[4]          # upper-left corner

    def features(self, lat, lon):
        r = int((self.lat0 - lat) / self.res_y); c = int((lon - self.lon0) / self.res_x)
        dy = 111320.0 * self.res_y; dx = 111320.0 * math.cos(math.radians(lat)) * self.res_x
        hr, hc = int(math.ceil(RADIUS_M / dy)) + 1, int(math.ceil(RADIUS_M / dx)) + 1
        if r - hr < 0 or c - hc < 0 or r + hr >= self.a.shape[0] or c + hc >= self.a.shape[1]:
            return None
        win = self.a[r - hr:r + hr + 1, c - hc:c + hc + 1]
        # distance from the point to each pixel centre
        ys = (self.lat0 - (np.arange(r - hr, r + hr + 1) + 0.5) * self.res_y - lat) * 111320.0
        xs = (self.lon0 + (np.arange(c - hc, c + hc + 1) + 0.5) * self.res_x - lon) * 111320.0 * math.cos(math.radians(lat))
        inside = ys[:, None] ** 2 + xs[None, :] ** 2 <= RADIUS_M ** 2
        v = win[inside]
        v = v[v != WC_NODATA]
        if v.size == 0:
            return None
        return dict(builtup_pct_250m=100.0 * np.isin(v, list(WC_BUILT)).mean(),
                    vegetation_pct_250m=100.0 * np.isin(v, list(WC_VEG)).mean(),
                    worldcover_pixels_250m=int(v.size))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--rasters"); ap.add_argument("--gee")
    a = ap.parse_args()

    d = pd.read_csv(a.inp)
    n0 = len(d)

    # 1. one-hot cause indicators
    cat = d.cause_category.fillna("")
    for c in CAUSES:
        d[f"cause_{c}"] = cat.str.split(";").apply(lambda xs, c=c: int(c in xs))
    d["cause_unknown"] = (cat.str.strip() == "").astype(int)

    # 2. coordinate eligibility
    d["geo_coord_status"] = d.apply(coord_status, axis=1)
    eligible = d.geo_coord_status.eq("usable")
    d["geo_extraction_eligible"] = eligible

    for c in GEO_COLS + ["srtm_pixels_250m", "worldcover_pixels_250m"]:
        d[c] = np.nan
    d["geo_feature_source"] = ""
    d["geo_extraction_status"] = np.where(d.geo_coord_status.eq("missing"), "excluded_missing_coords",
                                 np.where(eligible, "pending_raster_data", "excluded_uncertain_coords"))

    if a.rasters:
        srtm = SRTM(srtm_tiles(a.rasters))
        wcp = [f for f in os.listdir(a.rasters) if f.startswith("ESA_WorldCover") and f.endswith("_Map.tif")]
        wc = WorldCover(os.path.join(a.rasters, wcp[0])) if wcp else None
        for i in d.index[eligible]:
            lat, lon = d.at[i, "latitude"], d.at[i, "longitude"]
            got = []
            s = srtm.features(lat, lon) if srtm.paths else None
            if s:
                for k, v in s.items(): d.at[i, k] = v
                got.append("SRTM GL1 v3 (local tiles)")
            w = wc.features(lat, lon) if wc else None
            if w:
                for k, v in w.items(): d.at[i, k] = v
                got.append("ESA WorldCover v200 2021 (local tile)")
            d.at[i, "geo_feature_source"] = " + ".join(got)
            d.at[i, "geo_extraction_status"] = "extracted" if len(got) == 2 else ("partial" if got else "no_raster_coverage")

    if a.gee:
        g = pd.read_csv(a.gee).set_index("hotspot_id")
        for i in d.index[eligible]:
            h = d.at[i, "hotspot_id"]
            if h in g.index:
                for k in GEO_COLS:
                    if k in g.columns: d.at[i, k] = g.at[h, k]
                d.at[i, "geo_feature_source"] = "Google Earth Engine: USGS/SRTMGL1_003 + ESA/WorldCover/v200"
                d.at[i, "geo_extraction_status"] = "extracted" if d.loc[i, GEO_COLS].notna().all() else "partial"

    for c in GEO_COLS:
        d[c] = d[c].astype(float).round(3)

    assert len(d) == n0 == d.hotspot_id.nunique()
    d.to_csv(a.out, index=False)
    print(f"wrote {a.out}: {len(d)} rows")
    print(d.geo_extraction_status.value_counts().to_string())


if __name__ == "__main__":
    main()
