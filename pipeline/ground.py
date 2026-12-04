"""One command for the whole ground layer: fetch, terrain metrics, X-factor, checks, web files.

Run from the repo root:
    python -m pipeline.ground            # fetch everything, then build
    python -m pipeline.ground --offline  # rebuild from what's already on disk

Order (each step is also runnable on its own):
  fetch_osm_extended  OpenStreetMap drains/culverts, water bodies, underpasses, flyovers, service lanes, roads
  fetch_gsw           JRC Global Surface Water (lost water bodies)
  fetch_fabdem        FABDEM bare-earth DEM (optional: without it, Copernicus + a building correction)
  fetch_gmda          GMDA OneMap (optional: validation only)
  terrain_metrics     per-cell and per-hotspot terrain metrics
  x_factor            the X-factor, 100 m grid, possible unlisted hotspots, web overlay, deck map
  validate_xfactor    docs/X_FACTOR.md
  validate_gmda       docs/VALIDATION_GMDA.md (if GMDA data was fetched)
  compare_scoring     docs/BACKTEST.md
  web_layers          web/public/layers/
A source that can't be reached is recorded in data/external/provenance.json and
the build carries on without it.
"""
import argparse
import importlib
import sys

FETCH = ["pipeline.fetch_osm_extended", "pipeline.fetch_gsw", "pipeline.fetch_fabdem", "pipeline.fetch_gmda"]
OPTIONAL = {"pipeline.fetch_fabdem", "pipeline.fetch_gmda", "model.validate_gmda"}
BUILD = ["pipeline.terrain_metrics", "model.x_factor", "model.validate_xfactor", "model.validate_gmda",
         "model.compare_scoring", "pipeline.web_layers"]


def step(name: str) -> bool:
    print(f"\n=== {name} ===", flush=True)
    try:
        importlib.import_module(name).main()
        return True
    except SystemExit as e:
        if e.code in (None, 0):
            return True
        print(f"{name}: {e}", flush=True)
    except Exception as e:  # noqa: BLE001 - report and decide below
        print(f"{name} failed: {type(e).__name__}: {e}", flush=True)
    if name in OPTIONAL:
        print(f"(optional, carrying on without {name})", flush=True)
        return True
    return False


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--offline", action="store_true", help="skip downloads; rebuild from data on disk")
    args = p.parse_args()
    for name in ([] if args.offline else FETCH) + BUILD:
        if not step(name):
            sys.exit(f"Stopped at {name}.")
    print("\nDone. Ground model used:", end=" ")
    import json
    from pipeline.config import NETWORK_DIR
    print(json.loads((NETWORK_DIR / "x_factor_meta.json").read_text())["ground_model"])


if __name__ == "__main__":
    main()
