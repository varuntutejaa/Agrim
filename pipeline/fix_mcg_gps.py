"""Correct the MCG hotspot list's broken GPS, only where the evidence is clear.

The printed GPS in data/mcg_hotspots.csv is never edited. This writes
data/mcg_gps_fixes.csv, one row per entry whose printed GPS can't be used as it
is, saying what was done and why. pipeline/training_table.py applies a row only
when its status is corrected, approximate or merged.

Run from the repo root (looks names up on OpenStreetMap Nominatim, cached, at most
one request a second):
    python -m pipeline.fix_mcg_gps

How each entry is handled
  corrected    The printed numbers have a typo. Every one-character fix of the bad
               number is tried (a dropped zero put back after the decimal point, one
               extra character removed, one digit changed). A fix must land in the
               study area and within NEAR_KM of another point of the same ward (of
               the zone when the ward has no other point). Then, in order:
                 1. a fix that gives exactly the GPS of another row of the list wins
                    (the list repeats GPS for neighbouring places, e.g. rows 4 and 5);
                 2. dropped-zero and extra-character fixes come before changed digits
                    (the more common keying slips), the nearest to OpenStreetMap's
                    location for the place first, within OSM_KM of it;
                 3. with no OpenStreetMap match, a fix is used only if it is the only
                    one that passes.
  approximate  No GPS, or no fix passes: OpenStreetMap's location for the place name
               (a village, sector or society centre, not the exact spot).
  merged       An unnumbered line of the list that gives the GPS of a numbered entry.
  not_found    Nothing to look up (no place name), or no match anywhere.
"""
import csv
import math

import requests

from pipeline.config import DATA_DIR, DEM_BBOX, USER_AGENT
from pipeline.geocode_hotspots import NOMINATIM_URL, cached_get
from pipeline import training_table as tt

OUT = DATA_DIR / "mcg_gps_fixes.csv"
NEAR_KM = 3.0
OSM_KM = 1.5
SAME_M = 5

# What to look up on OpenStreetMap: the locality in each entry's name or landmark.
QUERY = {
    "MCG-005": "Dundahera, Gurugram",
    "MCG-018": "Bajghera, Gurugram",
    "MCG-052": "South City II, Gurugram",
    "MCG-053": "South City II, Gurugram",
    "MCG-054": "South City II, Gurugram",
    "MCG-076": "Bandhwari, Gurugram",
    "MCG-085": "Ardee City, Gurugram",
    "MCG-086": "Wazirabad, Gurugram",
    "MCG-122": "Subhash Nagar, Gurugram",
    "MCG-142": "Sector 5, Gurugram",
    "MCG-152": "Shingha Chowk, Gurugram",
}
# Places OpenStreetMap lacks: their Wikidata entry (a village's coordinates), used only as an
# approximate centre. Bandhwari: OSM has the landfill only, not the village.
WIKIDATA = {"MCG-076": "Q4854574"}

# Unnumbered lines of the list that carry a numbered entry's GPS: (line's name, entry it belongs to).
# None now: the two such lines were merged PDF cells (rows 78-79, rows 95-96) that text extraction moved
# to the end of their page; data/mcg_hotspots.csv now gives those values on their own rows.
MERGE: dict[str, str] = {}

COLUMNS = ["id", "name", "printed_gps", "status", "lat", "lon", "method", "evidence", "osm_query", "osm_label", "osm_km"]


def osm(query: str):
    """First OpenStreetMap match inside the study area, or None."""
    south, west, north, east = DEM_BBOX
    params = {"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "in",
              "viewbox": f"{west},{north},{east},{south}", "bounded": 1}

    def fetch():
        import time
        time.sleep(1.1)
        r = requests.get(NOMINATIM_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=30)
        r.raise_for_status()
        return r.json()

    hits = cached_get("nominatim-study-area:" + query, fetch, False)
    return hits[0] if hits else None


def wikidata_place(qid: str):
    """(lat, lon, label) of a Wikidata entry's coordinate location (P625), cached."""
    def fetch():
        import time
        time.sleep(1.1)
        r = requests.get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json",
                         headers={"User-Agent": USER_AGENT}, timeout=30)
        r.raise_for_status()
        ent = r.json()["entities"][qid]
        c = ent["claims"]["P625"][0]["mainsnak"]["datavalue"]["value"]
        return {"lat": c["latitude"], "lon": c["longitude"], "label": ent["labels"]["en"]["value"],
                "description": ent.get("descriptions", {}).get("en", {}).get("value", "")}
    return cached_get("wikidata:" + qid, fetch, False)


def one_char_fixes(text: str):
    """(value, kind) for every one-character edit of a printed number."""
    out = set()
    if "." in text:
        i = text.index(".")
        out.add((text[:i + 1] + "0" + text[i + 1:], "dropped zero"))
    for i in range(len(text)):
        if text[i] != ".":
            out.add((text[:i] + text[i + 1:], "extra character"))
        if text[i].isdigit():
            for d in "0123456789":
                if d != text[i]:
                    out.add((text[:i] + d + text[i + 1:], "changed digit"))
    res = []
    for s, kind in out:
        try:
            res.append((float(s), kind))
        except ValueError:
            pass
    return res


def in_area(lat, lon):
    s, w, n, e = DEM_BBOX
    return s <= lat <= n and w <= lon <= e


def main():
    listed, no_gps = tt.read_list(apply_fixes=False)
    shown, bad = tt.check_points(listed)
    by_id = {p["id"]: p for p in listed}
    need = [x["id"] for x in no_gps + bad]

    def near_ward(p, lat, lon):
        same = [q for q in shown if q["ward"] == p["ward"] and q["id"] != p["id"]] or \
               [q for q in shown if q["zone"] == p["zone"] and q["id"] != p["id"]]
        return bool(same) and min(tt._km((lat, lon), (q["lat"], q["lon"])) for q in same) <= NEAR_KM

    rows = []
    for x in no_gps + bad:
        pid = x["id"]
        p = by_id.get(pid)
        row = {"id": pid, "name": x["name"], "printed_gps": x.get("gps", "") or (p["source_gps"] if p else ""),
               "status": "not_found", "lat": "", "lon": "", "method": "", "evidence": "", "osm_query": "", "osm_label": "", "osm_km": ""}
        q = QUERY.get(pid)
        hit = osm(q) if q else None
        if q:
            row["osm_query"] = q
            row["osm_label"] = hit["display_name"] if hit else "no match"
        here = (float(hit["lat"]), float(hit["lon"])) if hit else None

        # 1) one-character fixes of the printed numbers
        chosen = None
        if p is not None:
            nums = [p["source_gps"].replace("N", "").replace("E", "")]
            parts = tt.re.findall(r"\d+\.\d+", nums[0])
            lat_t, lon_t = parts[0], parts[1]
            s, w, n, e = DEM_BBOX
            lat_bad, lon_bad = not (s <= p["lat"] <= n), not (w <= p["lon"] <= e)
            cands = []
            if not (lat_bad and lon_bad):                       # one edit only
                if lat_bad or not lon_bad:
                    cands += [(v, p["lon"], k, "latitude") for v, k in one_char_fixes(lat_t)]
                if lon_bad or not lat_bad:
                    cands += [(p["lat"], v, k, "longitude") for v, k in one_char_fixes(lon_t)]
            cands = [c for c in cands if in_area(c[0], c[1]) and near_ward(p, c[0], c[1])]
            others = [o for o in listed if o["id"] != pid and in_area(o["lat"], o["lon"])]
            match = [(c, o) for c in cands for o in others if tt._km((c[0], c[1]), (o["lat"], o["lon"])) * 1000 <= SAME_M]
            if match:
                c, o = match[0]
                chosen = (c, f"{c[2]} in the {c[3]}; the fixed GPS is exactly that of {o['id']} ({o['name']}) in the same list")
            elif here and cands:
                rank = {"dropped zero": 0, "extra character": 0, "changed digit": 1}
                ok = sorted([c for c in cands if tt._km((c[0], c[1]), here) <= OSM_KM],
                            key=lambda c: (rank[c[2]], tt._km((c[0], c[1]), here)))
                if ok:
                    c = ok[0]
                    alts = len({(round(a[0], 6), round(a[1], 6)) for a in ok}) - 1
                    place = ", ".join(x.strip() for x in hit["display_name"].split(",")[:2])
                    chosen = (c, f"{c[2]} in the {c[3]}; {tt._km((c[0], c[1]), here):.2f} km from OpenStreetMap's "
                                 f"{place}" + (f" ({alts} other fix(es) also within {OSM_KM} km)" if alts else ""))
            elif not here:
                distinct = {(round(c[0], 6), round(c[1], 6)): c for c in cands}
                if len(distinct) == 1:
                    c = next(iter(distinct.values()))
                    chosen = (c, f"{c[2]} in the {c[3]}; the only one-character fix inside Gurugram near the rest of "
                                 f"ward {p['ward']} (OpenStreetMap has no entry for this name)")
        if chosen:
            c, why = chosen
            row.update(status="corrected", lat=f"{c[0]:.7f}".rstrip("0").rstrip("."), lon=f"{c[1]:.7f}".rstrip("0").rstrip("."),
                       method="one-character fix", evidence=why,
                       osm_km=f"{tt._km((c[0], c[1]), here):.2f}" if here else "")
        elif not here and pid in WIKIDATA:
            wd = wikidata_place(WIKIDATA[pid])
            row.update(status="approximate", lat=f"{wd['lat']:.6f}", lon=f"{wd['lon']:.6f}", method="Wikidata place",
                       evidence=f"no usable GPS and no OpenStreetMap village; centre of {wd['label']} ({wd['description']}) "
                                f"on Wikidata {WIKIDATA[pid]}, not the exact spot", osm_km="")
        elif here:
            row.update(status="approximate", lat=f"{here[0]:.6f}", lon=f"{here[1]:.6f}", method="OpenStreetMap place",
                       evidence=f"no usable GPS; centre of {hit['display_name'].split(',')[0]} on OpenStreetMap ({hit.get('type')}), "
                                f"not the exact spot", osm_km="0")
        else:
            row["evidence"] = ("no place name to look up" if not q else
                               "no one-character fix fits (both numbers are off) and OpenStreetMap has no such village"
                               if p is not None else "OpenStreetMap has no match")
        rows.append(row)

    # Unnumbered lines that carry a numbered entry's GPS.
    for p in listed:
        target = MERGE.get(p["name"])
        if target:
            rows = [r for r in rows if r["id"] != target]
            rows.append({"id": target, "name": "Sheeba Appartment", "printed_gps": "", "status": "corrected",
                         "lat": f"{p['lat']}", "lon": f"{p['lon']}", "method": "GPS from the list's own line",
                         "evidence": f"the list prints this entry's GPS on a separate unnumbered line ('{p['name']}', after row 115)",
                         "osm_query": "", "osm_label": "", "osm_km": ""})
            rows.append({"id": p["id"], "name": p["name"], "printed_gps": p["source_gps"], "status": "merged",
                         "lat": "", "lon": "", "method": f"merged into {target}", "evidence": "same place as the numbered entry",
                         "osm_query": "", "osm_label": "", "osm_km": ""})

    rows.sort(key=lambda r: r["id"])
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {OUT.relative_to(DATA_DIR.parent)} ({len(rows)} rows; {len(need)} entries needed attention)")
    for r in rows:
        print(f"  {r['id']:<8} {r['status']:<11} {r['lat']:>11} {r['lon']:>11}  {r['evidence'][:110]}")


if __name__ == "__main__":
    main()
