"""FABDEM: the Copernicus 30 m DEM with buildings and forests removed (bare ground).

Run from the repo root:
    python -m pipeline.fetch_fabdem

Why: Copernicus GLO-30 is a surface model, so in dense Gurugram it sees roofs,
and water "flows" around buildings. FABDEM (Hawker et al. 2022, University of
Bristol) removes them with machine learning, which is closer to the ground water
actually runs on.

How: FABDEM is published as 10 x 10 degree zip files (~1.9 GB). The server
allows partial downloads, so this reads only the zip's index and the two 1 x 1
degree tiles that cover our box (N28E076, N28E077), then puts them on our grid.

Writes data/dem/fabdem_utm30.tif (gitignored).
Licence: CC BY-NC-SA 4.0, NON-COMMERCIAL use only. Fine for this pilot; a paid
MCG deployment would need a licence from the authors or another bare-earth DEM.
"""
import io
import math
import time

import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT

from pipeline import raster_grid as g
from pipeline.config import DEM_BBOX, DEM_DIR
from pipeline.provenance import GENERIC_UA, failed, record

ZIP_URL = "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/N20E070-N30E080_FABDEM_V1-2.zip"
FABDEM_TIF = DEM_DIR / "fabdem_utm30.tif"
TILE_DIR = DEM_DIR / "fabdem_tiles"
LICENCE = "CC BY-NC-SA 4.0 (non-commercial)"
ATTRIBUTION = ("FABDEM V1-2: Hawker, L., Uhe, P., Paulo, L., Sosa, J., Savage, J., Sampson, C., Neal, J. (2022). "
               "A 30 m global map of elevation with forests and buildings removed. Environ. Res. Lett. 17 024016. "
               "University of Bristol. Contains Copernicus DEM data (© DLR e.V. 2010-2014 and © Airbus Defence "
               "and Space GmbH 2014-2018, provided under COPERNICUS by the EU and ESA).")


class HttpRangeFile(io.RawIOBase):
    """A read-only, seekable file over HTTP range requests (so zipfile reads only what it needs)."""

    def __init__(self, url: str):
        self.url, self.pos = url, 0
        self.s = requests.Session()
        self.s.headers["User-Agent"] = GENERIC_UA
        self.size = int(self.s.head(url, allow_redirects=True, timeout=60).headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        self.pos = {io.SEEK_SET: offset, io.SEEK_CUR: self.pos + offset, io.SEEK_END: self.size + offset}[whence]
        return self.pos

    def readinto(self, b):
        # At most 1 MB per request: the server is slow, and a stalled request is then cheap to retry.
        n = min(len(b), self.size - self.pos, 1 << 20)
        if n <= 0:
            return 0
        for attempt in range(5):
            try:
                r = self.s.get(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"}, timeout=120)
                r.raise_for_status()
                data = r.content
                break
            except requests.RequestException:
                if attempt == 4:
                    raise
                time.sleep(2 * (attempt + 1))
        b[: len(data)] = data
        self.pos += len(data)
        return len(data)


def tiles_for_bbox(bbox=DEM_BBOX) -> list[str]:
    south, west, north, east = bbox
    return [f"N{lat:02d}E{lon:03d}" for lat in range(math.floor(south), math.floor(north) + 1)
            for lon in range(math.floor(west), math.floor(east) + 1)]


def main():
    import zipfile
    TILE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(io.BufferedReader(HttpRangeFile(ZIP_URL), buffer_size=1 << 20))
        names = zf.namelist()
        paths = []
        for tile in tiles_for_bbox():
            name = next((n for n in names if n.split("/")[-1].startswith(tile) and n.endswith(".tif")), None)
            if not name:
                raise RuntimeError(f"tile {tile} not in the zip")
            out = TILE_DIR / name.split("/")[-1]
            if not out.exists():
                print(f"Reading {name} ({zf.getinfo(name).compress_size / 1e6:.0f} MB) ...", flush=True)
                out.write_bytes(zf.read(name))
            paths.append(out)
    except Exception as e:  # noqa: BLE001 - report any failure and stop
        failed("fabdem", url=ZIP_URL, reason=f"{type(e).__name__}: {e}")
        raise SystemExit(f"FABDEM not available: {e}")

    dem = np.full((g.HEIGHT, g.WIDTH), np.nan, np.float32)
    for p in paths:
        with rasterio.open(p) as src, WarpedVRT(src, crs=g.CRS, transform=g.TRANSFORM, width=g.WIDTH,
                                                height=g.HEIGHT, resampling=Resampling.bilinear,
                                                nodata=np.nan, dtype="float32") as vrt:
            part = vrt.read(1)
        part[part < -1000] = np.nan
        fill = np.isnan(dem) & np.isfinite(part)
        dem[fill] = part[fill]
    missing = float(np.isnan(dem).mean())
    if missing > 0.001:
        failed("fabdem", url=ZIP_URL, reason=f"{missing:.1%} of the grid has no FABDEM value")
        raise SystemExit(f"{missing:.1%} of the grid has no FABDEM value")
    with rasterio.open(FABDEM_TIF, "w", **g.profile("float32", nodata=np.nan)) as dst:
        dst.write(dem, 1)
    record("fabdem", url=ZIP_URL, licence=LICENCE, attribution=ATTRIBUTION,
           outputs=[str(FABDEM_TIF.relative_to(DEM_DIR.parent.parent))],
           counts={"tiles": len(paths), "cells": int(dem.size)},
           notes="Two 1x1 degree tiles read from the 10x10 degree zip by HTTP range requests; bilinear to the UTM 43N 30 m grid.")
    print(f"Wrote {FABDEM_TIF}: elevation {np.nanmin(dem):.0f}-{np.nanmax(dem):.0f} m")


if __name__ == "__main__":
    main()
