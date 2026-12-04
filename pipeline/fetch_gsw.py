"""JRC Global Surface Water: where water used to be, and where it has gone.

Run from the repo root (after pipeline.fetch_landcover):
    python -m pipeline.fetch_gsw

Source: EC JRC / Google Global Surface Water v1.4 (1984-2021), 30 m Landsat,
read straight from Google's public bucket (partial reads, no account).
  occurrence   % of months with water, 1984-2021
  transitions  class of change between the first and last year:
               3 = lost permanent, 6 = lost seasonal (water in 1984, gone by 2021)

"Lost water body" here = a 30 m cell whose transition class is lost permanent
or lost seasonal AND that is mostly built up today (ESA WorldCover 2021,
built-up share >= 50%). These are ponds and johads that were filled and built
on: water that used to collect there has nowhere to go.

Writes
  data/landcover/gsw_occurrence_utm30.tif, gsw_transitions_utm30.tif  (gitignored)
  data/network/lost_water.geojson   polygons of lost-and-built cells (derived, committed)
"""
import json

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import shapes
from rasterio.warp import reproject
from rasterio.windows import from_bounds
from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform as shp_transform

from pipeline import raster_grid as g
from pipeline.config import BUILTUP_TIF, DATA_DIR, DEM_BBOX, LANDCOVER_DIR, NETWORK_DIR
from pipeline.provenance import failed, record

BASE = "https://storage.googleapis.com/global-surface-water/downloads2021/{layer}/{layer}_70E_30Nv1_4_2021.tif"
OCC_TIF = LANDCOVER_DIR / "gsw_occurrence_utm30.tif"
TRANS_TIF = LANDCOVER_DIR / "gsw_transitions_utm30.tif"
LOST_GEOJSON = NETWORK_DIR / "lost_water.geojson"
LOST_CLASSES = (3, 6)          # lost permanent, lost seasonal
BUILT_MIN = 0.5
LICENCE = "Free of charge with attribution (Copernicus / JRC data policy)"
ATTRIBUTION = ("Source: EC JRC/Google. Pekel, J.-F., Cottam, A., Gorelick, N., Belward, A. S. (2016). "
               "High-resolution mapping of global surface water and its long-term changes. Nature 540, 418-422.")


def read_layer(layer: str, resampling) -> np.ndarray:
    url = BASE.format(layer=layer)
    south, west, north, east = DEM_BBOX
    with rasterio.open(url) as src:
        win = from_bounds(west - 0.01, south - 0.01, east + 0.01, north + 0.01, src.transform)
        data = src.read(1, window=win)
        tr, crs = src.window_transform(win), src.crs
    out = np.zeros((g.HEIGHT, g.WIDTH), np.float32)
    reproject(data.astype(np.float32), out, src_transform=tr, src_crs=crs, dst_transform=g.TRANSFORM,
              dst_crs=g.CRS, resampling=resampling, src_nodata=255, dst_nodata=0)
    return out


def main():
    try:
        occ = read_layer("occurrence", Resampling.average)
        trans = read_layer("transitions", Resampling.nearest)
    except Exception as e:  # noqa: BLE001
        failed("jrc_gsw", url=BASE.format(layer="{occurrence,transitions}"), reason=f"{type(e).__name__}: {e}")
        raise SystemExit(f"JRC GSW not available: {e}")
    LANDCOVER_DIR.mkdir(parents=True, exist_ok=True)
    for path, arr, dt in ((OCC_TIF, occ, "float32"), (TRANS_TIF, trans, "uint8")):
        with rasterio.open(path, "w", **g.profile(dt)) as dst:
            dst.write(arr.astype(dt), 1)

    with rasterio.open(BUILTUP_TIF) as src:
        built = src.read(1)
    lost = np.isin(trans.astype(np.uint8), LOST_CLASSES)
    lost_built = lost & (built >= BUILT_MIN)

    polys = [shape(geom) for geom, v in shapes(lost_built.astype(np.uint8), mask=lost_built, transform=g.TRANSFORM) if v == 1]
    merged = unary_union(polys) if polys else None
    feats = []
    if merged is not None:
        parts = list(getattr(merged, "geoms", [merged]))
        for p in parts:
            ll = shp_transform(lambda x, y: g.utm_to_lonlat(x, y), p.simplify(10))
            feats.append({"type": "Feature", "geometry": json.loads(json.dumps(mapping(ll))),
                          "properties": {"area_m2": round(p.area)}})
    NETWORK_DIR.mkdir(parents=True, exist_ok=True)
    LOST_GEOJSON.write_text(json.dumps({
        "type": "FeatureCollection",
        "meta": {"source": "EC JRC/Google Global Surface Water v1.4 transitions (classes 3, 6) x ESA WorldCover 2021 built-up >= 50%",
                 "attribution": ATTRIBUTION, "is_synthetic": False},
        "features": feats}))
    cells = {"lost_cells": int(lost.sum()), "lost_and_built_cells": int(lost_built.sum()),
             "lost_and_built_km2": round(float(lost_built.sum()) * g.CELL_AREA_KM2, 3), "polygons": len(feats),
             "ever_water_cells": int((occ > 0).sum())}
    record("jrc_gsw", url=BASE.format(layer="{occurrence,transitions}"), licence=LICENCE, attribution=ATTRIBUTION,
           outputs=[str(OCC_TIF.relative_to(DATA_DIR.parent)), str(TRANS_TIF.relative_to(DATA_DIR.parent)),
                    str(LOST_GEOJSON.relative_to(DATA_DIR.parent))],
           counts=cells, notes="Tile 70E_30N, windowed to the terrain box; occurrence averaged, transitions nearest, to the 30 m UTM grid.")
    print(f"GSW: {cells}")


if __name__ == "__main__":
    main()
