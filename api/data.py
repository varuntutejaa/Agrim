"""Read the pipeline's geographic files for the API (re-read only when they change on disk).

Only context layers live here (DEM-derived streams, OpenStreetMap drains, proposed sensor sites).
Risk comes from the MCG flood-risk engine alone (api/risk.py).
"""
import json

from pipeline.config import NETWORK_DIR

_cache: dict = {}


def _read_json_cached(path):
    mtime = path.stat().st_mtime
    hit = _cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    data = json.loads(path.read_text())
    _cache[path] = (mtime, data)
    return data


# Files written by pipeline/build_network.py (small, committed to the repo).
NETWORK_FILES = {
    "streams": NETWORK_DIR / "streams.geojson",
    "drains": NETWORK_DIR / "drains.geojson",
}


def network_file(name: str):
    """Contents of one network file, or None if the network hasn't been built yet."""
    path = NETWORK_FILES[name]
    return _read_json_cached(path) if path.exists() else None
