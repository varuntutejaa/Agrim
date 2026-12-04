"""Where every external layer came from: URL, date fetched, licence, attribution.

Each fetch script calls record(...) after a successful download, or failed(...)
when a source can't be reached, so data/external/provenance.json always says
what Agrim used and what it tried and couldn't get. The Sources page lists
the same datasets.
"""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from pipeline.config import DATA_DIR, TIMEZONE

PROVENANCE_JSON = DATA_DIR / "external" / "provenance.json"

# A plain identity for public services (no personal contact details).
GENERIC_UA = "Agrim-flood-prototype/0.1 (SustainX 2026; non-commercial research)"


def _load() -> dict:
    return json.loads(PROVENANCE_JSON.read_text()) if PROVENANCE_JSON.exists() else {}


def _save(d: dict):
    PROVENANCE_JSON.parent.mkdir(parents=True, exist_ok=True)
    PROVENANCE_JSON.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")


def _now() -> str:
    return datetime.now(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds")


def record(layer: str, *, url: str, licence: str, attribution: str, outputs: list[str],
           counts: dict | None = None, notes: str = ""):
    d = _load()
    d[layer] = {"status": "ok", "url": url, "fetched_at": _now(), "licence": licence,
                "attribution": attribution, "outputs": outputs, "counts": counts or {}, "notes": notes}
    _save(d)


def clear(layer: str):
    """Drop an old failure once that part has been fetched successfully."""
    d = _load()
    if d.get(layer, {}).get("status") == "failed":
        del d[layer]
        _save(d)


def failed(layer: str, *, url: str, reason: str):
    d = _load()
    d[layer] = {"status": "failed", "url": url, "tried_at": _now(), "reason": reason}
    _save(d)
