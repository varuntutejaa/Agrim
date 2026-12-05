"""MCG's waterlogging-prone points for the live map and Agrim Sathi.

Writes web/public/layers/mcg_points.json from data/mcg_hotspots.csv (GPS as printed)
and data/mcg_gps_fixes.csv (evidence-backed fixes; run pipeline.fix_mcg_gps first).
No weather or model data here: the map adds live data in the browser.

    python -m pipeline.mcg_points
"""
import csv
import json

from pipeline.config import ROOT
from pipeline import training_table as tt

OUT = ROOT / "web" / "public" / "layers" / "mcg_points.json"
KEEP = ("ward", "zone", "landmark", "cause", "source_gps", "gps_status", "gps_note", "note")


def build() -> dict:
    listed, skipped = tt.read_list()
    shown, bad = tt.check_points(listed)
    rows = list(csv.DictReader(tt.HOTSPOT_LIST.open()))
    serials = sorted({int(r["sr_no"]) for r in rows if r["sr_no"].strip()})
    missing = [n for n in range(1, max(serials) + 1) if n not in serials]
    return {
        "meta": {
            "source": "MCG, Monsoon Preparedness: Waterlogging Hotspot Identification and Point of Contacts "
                      "(place, ward, zone, landmark, cause, GPS; contact names and numbers left out)",
            "list_lines": len(rows), "serials_in_list": len(serials), "serials_absent_from_list": missing,
            "points": len(shown), "skipped": skipped + bad,
            "gps_rule": "GPS as printed; broken entries fixed only with evidence (data/mcg_gps_fixes.csv). "
                        "gps_status 'approximate' = a village or sector centre, not the exact spot.",
        },
        "points": [{"id": p["id"], "name": p["name"], "lat": p["lat"], "lon": p["lon"], **{k: p.get(k) for k in KEEP}}
                   for p in shown],
    }


def main():
    out = build()
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    m = out["meta"]
    print(f"Wrote {OUT.relative_to(ROOT)}: {m['points']} points from {m['list_lines']} lines "
          f"({m['serials_in_list']} serials; absent from the list: {m['serials_absent_from_list'] or 'none'}).")
    for x in m["skipped"]:
        print(f"  not on the map: {x['id']} {x['name']}: {x['why']}")


if __name__ == "__main__":
    main()
