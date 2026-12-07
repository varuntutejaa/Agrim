"""One command for the ground layers: fetch, terrain metrics, web files.

Run from the repo root:
    python -m pipeline.ground            # fetch everything, then build
    python -m pipeline.ground --offline  # rebuild from what's already on disk

Order (each step is also runnable on its own):
  fetch_osm_extended  OpenStreetMap drains/culverts, water bodies, underpasses, flyovers, service lanes, roads
  fetch_gsw           JRC Global Surface Water (lost water bodies)
  fetch_fabdem        FABDEM bare-earth DEM (optional: without it, Copernicus + a building correction)
  fetch_gmda          GMDA OneMap (optional: validation only)
  terrain_metrics     per-cell and per-hotspot terrain metrics
  web_layers          web/public/layers/
These are map and geography layers only. Flood risk comes from the MCG risk
engine (flood_ml_engine/, api/engine.py, api/engine_live.py), nothing here.
A source that can't be reached is recorded in data/external/provenance.json and
the build carries on without it.
"""
import argparse
import importlib
import sys

FETCH = ["pipeline.fetch_osm_extended", "pipeline.fetch_gsw", "pipeline.fetch_fabdem", "pipeline.fetch_gmda"]
OPTIONAL = {"pipeline.fetch_fabdem", "pipeline.fetch_gmda"}
BUILD = ["pipeline.terrain_metrics", "pipeline.web_layers"]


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
    print("\nDone.")


if __name__ == "__main__":
    main()
