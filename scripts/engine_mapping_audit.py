"""Audit: the map's MCG points (web/public/layers/mcg_points.json) against the engine's hotspot list
(flood_ml_engine/data/hotspots/hotspot_vulnerability.csv), as joined by api.engine.mcg_links().

Both lists come from the same MCG PDF, parsed separately, so their numbering and GPS can differ.
For every map point it records the engine hotspot it was joined to, how (same place and name, or
MCG serial number), the distance and name similarity, whether serial, ward and zone agree, and the
engine's scoring status. Then it checks that no point is joined twice and that every engine record
is accounted for.

  PYTHONPATH=. .venv/bin/python scripts/engine_mapping_audit.py
writes docs/ENGINE_MAPPING_AUDIT.md and docs/engine_mapping_audit.csv; exits 1 if a check fails.
"""
import csv
import difflib
import json
import re
import sys
from collections import Counter

from api import engine
from pipeline.config import ROOT

OUT_MD = ROOT / "docs" / "ENGINE_MAPPING_AUDIT.md"
OUT_CSV = ROOT / "docs" / "engine_mapping_audit.csv"

# Engine records whose MCG serial differs from the map id, checked by hand against the PDF.
RENUMBERED = {
    154: "MCG-117b", 155: "MCG-124b", 156: "MCG-124c",    # the engine numbers MCG's extra lines 154-156
}


CORRECTIONS = [
    "", "## Correction made during this audit (7 Dec 2026)", "",
    "The first join put the map point **MCG-X1** (\"Teri Gram Faridabad road ... New Gwal Pahari\", no serial, ward or "
    "zone) on engine record 78 (ward 20, zone 4). Page 3 of the MCG PDF settles it: rows 78 and 79 (ward 20, zone 4) "
    "share one merged cell holding that place, GPS 28.429778333, 77.14457666 and cause \"Low lying area\". Agrim's "
    "transcription (`data/mcg_hotspots.csv`) had read the merged cell as a separate unnumbered line, because PDF text "
    "extraction put it at the end of the page (page 3 ends at row 86). Page 4 has the same problem for rows 95 and 96, "
    "which share one GPS, landmark and cause cell (28.4680992, 77.0882716; \"GMDA Chakkarpur Bandh overflow\"): the map "
    "had placed MCG-095 at the centre of Sector 28 from OpenStreetMap, 869 m away, and given MCG-096 the GPS from an "
    "\"unnumbered line after row 115\".", "",
    "Fixed in the transcription, so the map now shows what the PDF prints:", "",
    "- MCG-X1 is now **MCG-078** (ward 20, zone 4). Row 79 is the same place under a second serial and is not drawn twice; "
    "the engine also treats 79 as a repeat and leaves it unscored.",
    "- MCG-095 and MCG-096 are both at the printed GPS 28.4680992, 77.0882716 (`gps_status` \"as printed\").",
    "- The map still has 157 points. The engine join was right in both cases; only the map's data changed.",
    "- `data/training_table.json` (an hourly dataset kept for future model work; nothing in Agrim or the risk engine "
    "reads it) was built before this fix and still says MCG-X1 and the old MCG-095 position; rebuild it "
    "(`python -m pipeline.training_table`, needs the Open-Meteo archive) before it is used.",
]


def _s(x):
    return None if x is None or x != x else str(int(x)) if isinstance(x, float) else str(x)


def audit():
    pts = json.loads(engine.MCG_POINTS.read_text())["points"]
    v = engine._engine().vuln.set_index("hotspot_id")
    links = engine.mcg_links()
    owner = {}
    for hid, ids in links.items():
        for i in ids:
            owner.setdefault(i, []).append(hid)

    rows = []
    for p in pts:
        hids = owner.get(p["id"], [])
        hid = hids[0] if len(hids) == 1 else None
        r = v.loc[hid] if hid is not None else None
        m = re.match(r"MCG-(\d+)", p["id"])
        serial = int(m.group(1)) if m else None
        has_xy = r is not None and r.latitude == r.latitude
        km = engine._km(p["lat"], p["lon"], r.latitude, r.longitude) if has_xy else None
        sim = difflib.SequenceMatcher(None, engine._norm(p["name"]), engine._norm(r.hotspot_name_clean)).ratio() if r is not None else None
        how = "place+name" if km is not None and km <= 0.05 and sim >= 0.6 else "serial"
        ward_ok = None if r is None or p.get("ward") is None or r.ward != r.ward else _s(p["ward"]) == _s(r.ward)
        zone_ok = None if r is None or p.get("zone") is None or r.zone != r.zone else _s(p["zone"]) == _s(r.zone)
        multi = r is not None and len(links[hid]) > 1
        if len(hids) != 1:
            verdict, why = "FAIL", f"joined to {len(hids)} engine records"
        elif sim is not None and sim < 0.6:
            verdict, why = "REVIEW", "names differ"
        elif ward_ok is False or zone_ok is False:
            verdict, why = "REVIEW", "ward or zone differs"
        elif serial != hid and RENUMBERED.get(hid) != p["id"]:
            verdict, why = "REVIEW", f"map serial {serial} vs engine id {hid}"
        elif serial != hid:
            verdict, why = "OK", "engine numbers this extra line of the list differently"
        elif multi and km is not None and km > 0.05:
            verdict, why = "OK", "one MCG entry printed with several GPS points; the engine keeps the first"
        elif km is None:
            verdict, why = "OK", "engine has no usable GPS for this entry (not scored); joined by serial and name"
        elif km > 0.05:
            verdict, why = "OK", f"map uses an approximate place ({p.get('gps_status')}); engine leaves it unscored"
        else:
            verdict, why = "OK", ""
        rows.append({
            "map_id": p["id"], "map_name": p["name"], "map_ward": _s(p.get("ward")), "map_zone": _s(p.get("zone")),
            "map_gps_status": p.get("gps_status", ""), "engine_id": hid,
            "engine_name": None if r is None else r.hotspot_name_clean,
            "engine_ward": None if r is None else _s(r.ward), "engine_zone": None if r is None else _s(r.zone),
            "join": how, "distance_m": None if km is None else round(km * 1000),
            "name_similarity": None if sim is None else round(sim, 2),
            "serial_agrees": serial == hid, "ward_agrees": ward_ok, "zone_agrees": zone_ok,
            "engine_status": None if r is None else r.vulnerability_status,
            "engine_V": None if r is None or r.static_vulnerability_index != r.static_vulnerability_index else round(float(r.static_vulnerability_index), 1),
            "verdict": verdict, "why": why,
        })

    recs = []
    for hid, r in v.iterrows():
        ids = links.get(int(hid), [])
        if not ids:
            why = "no map point: " + (r.review_notes if isinstance(r.review_notes, str) and r.review_notes else "not on the map")
        elif len(ids) > 1:
            why = "several map points: the list prints several GPS points for this entry"
        else:
            why = ""
        recs.append({"engine_id": int(hid), "name": r.hotspot_name_clean, "status": r.vulnerability_status,
                     "map_ids": ids, "note": why})
    return pts, rows, recs, links


def checks(pts, rows, recs):
    joined = [r["map_id"] for r in rows if r["engine_id"] is not None]
    multi_ok = all(len(x["map_ids"]) == 1 or all("point" in p["name"] and "of" in p["name"]
                                                 for p in pts if p["id"] in x["map_ids"]) for x in recs)
    return [
        ("every map point is joined to exactly one engine record", len(joined) == len(pts) == len(set(joined))),
        ("no engine record takes points from two different MCG entries", multi_ok),
        ("every scored engine record (131) has a map point",
         all(x["map_ids"] for x in recs if not x["status"].startswith("not_scored"))),
        ("no map point fails", all(r["verdict"] != "FAIL" for r in rows)),
    ]


def write(pts, rows, recs, links):
    with OUT_CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    res = checks(pts, rows, recs)
    scored = sum(1 for x in recs if not x["status"].startswith("not_scored"))
    n_lines = json.loads(engine.MCG_POINTS.read_text())["meta"]["list_lines"]
    sims = [r["name_similarity"] for r in rows if r["name_similarity"] is not None]
    by_status = Counter(r["engine_status"] for r in rows)
    L = ["# MCG points on the map vs the risk engine's hotspot list", "",
         "Generated by `scripts/engine_mapping_audit.py` from `web/public/layers/mcg_points.json`, "
         "`flood_ml_engine/data/hotspots/hotspot_vulnerability.csv` and the join in `api/engine.py` "
         "(`mcg_links`). Per-point detail: [`engine_mapping_audit.csv`](engine_mapping_audit.csv).", "",
         "## Counts", "",
         f"- Map points: **{len(pts)}**: the list's {n_lines} lines, less row 79 (row 78's place again), with entries 41 and 48 "
         f"printed with 2 and 3 GPS points.",
         f"- Engine records: **{len(recs)}**, of which **{scored}** are scored and {len(recs) - scored} are not assessable.",
         f"- Map points joined: **{sum(1 for r in rows if r['engine_id'] is not None)}**, "
         f"by place and name {sum(1 for r in rows if r['join'] == 'place+name')}, by MCG serial {sum(1 for r in rows if r['join'] == 'serial')}.",
         f"- Map points on a scored engine record: **{sum(n for s, n in by_status.items() if s and not s.startswith('not_scored'))}**; "
         f"on a not-assessable one (grey on the map): {sum(n for s, n in by_status.items() if s and s.startswith('not_scored'))}.",
         "", "## Checks", ""]
    L += [f"- {'PASS' if ok else 'FAIL'}: {name}" for name, ok in res]
    L += [f"- Lowest name similarity of any joined pair: {min(sims):.2f} (1 = identical after normalising).",
          f"- Ward agrees for {sum(1 for r in rows if r['ward_agrees'])} of {len(rows)} points and zone for "
          f"{sum(1 for r in rows if r['zone_agrees'])}; it differs for "
          f"{sum(1 for r in rows if r['ward_agrees'] is False or r['zone_agrees'] is False)}.",
          "- MCG's own repeated entries (125 and 141, 129 and 130: same name and GPS under two serials) are kept as "
          "separate map points and separate engine records, each joined to its own serial."]
    L += CORRECTIONS
    L += ["", "## Map points to look at", "",
          "| Map point | Engine record | Join | Distance | Name match | Serial / ward / zone | Verdict | Why |",
          "|---|---|---|---|---|---|---|---|"]
    yn = lambda b: "-" if b is None else ("yes" if b else "**no**")
    for r in rows:
        if r["verdict"] != "OK" or r["why"]:
            L.append(f"| {r['map_id']} {r['map_name'][:40]} | {r['engine_id']} {str(r['engine_name'])[:40]} ({r['engine_status']}) | "
                     f"{r['join']} | {'-' if r['distance_m'] is None else str(r['distance_m']) + ' m'} | {r['name_similarity']} | "
                     f"{yn(r['serial_agrees'])} / {yn(r['ward_agrees'])} / {yn(r['zone_agrees'])} | {r['verdict']} | {r['why']} |")
    L += ["", "All other map points: same place (within 50 m), same name, same serial, ward and zone.", "",
          "## Engine records without exactly one map point", "", "| Engine record | Status | Map points | Note |", "|---|---|---|---|"]
    for x in recs:
        if len(x["map_ids"]) != 1:
            L.append(f"| {x['engine_id']} {x['name'][:50]} | {x['status']} | {', '.join(x['map_ids']) or '-'} | {x['note'].replace('|', ';')} |")
    OUT_MD.write_text("\n".join(L) + "\n")
    return res


if __name__ == "__main__":
    res = write(*audit())
    for name, ok in res:
        print("PASS" if ok else "FAIL", name)
    print("wrote", OUT_MD.relative_to(ROOT), "and", OUT_CSV.relative_to(ROOT))
    sys.exit(0 if all(ok for _, ok in res) else 1)
