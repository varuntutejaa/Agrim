"""Export APPROVED, non-demo field reports as training labels and a photo set.

Run from the repo root:
    python -m pipeline.export_field_reports            # uses FIELD_REPORTS_DB / DATABASE_URL
    python -m pipeline.export_field_reports --out-dir dataset_build

Writes
  <out>/field_labels.csv      same columns as flood_labels.csv:
                              date, location_id, location_name, flooded (yes/no), depth_cm, depth_text,
                              strength = "field_verified", source_url = "field-report:<id>" (not the photo),
                              evidence (the crew's answers), review_status = "approved by <officer>"
  <out>/photos/<depth_class>/<id>.jpg   one folder per class (ankle, knee, waist, vehicles_stuck, none):
                              a YOLOv8 classification layout, for a severity model later
  <out>/photos/manifest.csv   one row per photo

Rules
  - only status = approved and is_demo = false; pending, rejected and demo
    reports are never exported (the counts say how many were left out)
  - one row per (date, location): the deepest "yes" that day; "no" only if
    nobody reported water there that day. "No" answers are exported as
    flooded = no: they are the dry cases the model has never had.
  - a new place the officer approved without adding it to the places list has
    no location_id, so it can't be placed and is skipped (counted)
"""
import argparse
import csv
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from api import field_store
from api.field import DEPTH_CM, DEPTH_WORD, locations
from pipeline.config import ROOT, TIMEZONE

IST = ZoneInfo(TIMEZONE)
LABEL_COLUMNS = ["date", "location_id", "location_name", "flooded", "depth_cm", "depth_text", "strength",
                 "source_url", "evidence", "review_status"]
CLASSES = ["ankle", "knee", "waist", "vehicles_stuck", "none"]


def ist_date(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(IST).date().isoformat()


def evidence(r: dict) -> str:
    parts = [f"water={'yes' if r['water'] else 'no'}"]
    if r["water"]:
        parts += [f"depth={r['depth_class']}", f"duration={r['duration_class']}"]
    parts += [f"drains_blocked={r['drains_blocked']}", f"passable={r['passable']}",
              f"observed_at={r['observed_at']}", f"trigger={r['trigger']}"]
    if r.get("pin_lat") is not None:
        parts.append(f"pinned_at={r['pin_lat']:.6f},{r['pin_lon']:.6f}")
    if r.get("distance_to_spot_m") is not None:
        parts.append(f"gps_to_spot_m={r['distance_to_spot_m']:.0f}")
    if r.get("note"):
        parts.append(f"note={r['note']}")
    return "; ".join(parts)


def label_rows(reports: list[dict]) -> tuple[list[dict], int]:
    """One row per (date, location): deepest yes, else no. Returns (rows, skipped without a location)."""
    names = {x["location_id"]: x["name"] for x in locations()}
    best: dict[tuple, dict] = {}
    skipped = 0
    for r in reports:
        if not r.get("location_id"):
            skipped += 1
            continue
        key = (ist_date(r["observed_at"]), r["location_id"])
        cur = best.get(key)
        depth = DEPTH_CM.get(r["depth_class"] or "", 0) if r["water"] else -1
        cur_depth = (DEPTH_CM.get(cur["depth_class"] or "", 0) if cur["water"] else -1) if cur else None
        if cur is None or depth > cur_depth:
            best[key] = r
    rows = []
    for (day, loc), r in sorted(best.items()):
        rows.append({"date": day, "location_id": loc, "location_name": names.get(loc, r.get("new_place_name") or ""),
                     "flooded": "yes" if r["water"] else "no",
                     "depth_cm": DEPTH_CM[r["depth_class"]] if r["water"] else 0,
                     "depth_text": DEPTH_WORD[r["depth_class"]] if r["water"] else "no water",
                     "strength": "field_verified", "source_url": f"field-report:{r['id']}", "evidence": evidence(r),
                     "review_status": f"approved by {r['reviewed_by']}"})
    return rows, skipped


def export(out_dir: Path, st: field_store.Store | None = None) -> dict:
    st = st or field_store.store()
    reports = st.approved_for_export()
    rows, skipped = label_rows(reports)
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "field_labels.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LABEL_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    photos = out_dir / "photos"
    manifest = []
    for r in reports:
        if not r.get("photo_url"):
            continue
        data = st.get_photo(r["photo_url"].rsplit("/", 1)[-1])
        if data is None:
            continue
        cls = r["depth_class"] if r["water"] else "none"
        (photos / cls).mkdir(parents=True, exist_ok=True)
        path = photos / cls / f"{r['id']}.jpg"
        path.write_bytes(data)
        manifest.append({"report_id": r["id"], "class": cls, "path": str(path.relative_to(out_dir)),
                         "date": ist_date(r["observed_at"]), "location_id": r.get("location_id") or "",
                         "sha256": r["photo_sha256"], "photo_taken_at": r.get("photo_taken_at") or ""})
    if manifest or photos.exists():
        photos.mkdir(parents=True, exist_ok=True)
        with (photos / "manifest.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["report_id", "class", "path", "date", "location_id", "sha256", "photo_taken_at"])
            w.writeheader()
            w.writerows(manifest)
    counts = st.count()
    left_out = {k: v for k, v in counts.items() if k != "approved"}
    summary = {"approved_non_demo_reports": len(reports), "label_rows": len(rows), "photos": len(manifest),
               "skipped_without_location": skipped, "not_exported": left_out}
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out-dir", default=str(ROOT / "dataset_build"))
    s = export(Path(p.parse_args().out_dir))
    print(f"Exported {s['label_rows']} label rows from {s['approved_non_demo_reports']} approved, non-demo reports; "
          f"{s['photos']} photos.")
    print(f"Not exported (pending, rejected or demo): {s['not_exported'] or 'none'}; "
          f"skipped without a location: {s['skipped_without_location']}")


if __name__ == "__main__":
    main()
