import re, csv, sys
import pdfplumber
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


PDF = sys.argv[1]
OUT = ROOT / "data/hotspots/hotspots_master.csv"
LOG = ROOT / "results/data_quality/hotspots_data_issues.csv"

def clean(s):
    return re.sub(r"\s+", " ", (s or "").replace("\n", " ")).strip()

rows = []
with pdfplumber.open(PDF) as pdf:
    for p in pdf.pages:
        for t in p.extract_tables():
            for r in t:
                rows.append([clean(c) for c in r])

# keep data rows only (from first numeric Sr. No.)
start = next(i for i, r in enumerate(rows) if r[0] == "1")
rows = rows[start:]

issues = []
def log(hid, field, original, action, note):
    issues.append(dict(hotspot_id=hid, field=field, original_value=original, action=action, note=note))

# coords that pdfplumber dropped from the table but are in the page text
MISSING_GPS = {"29": "28.452512,77.004263", "58": "28.376033, 77.073950", "87": "28.4394786,77.0888355"}

recs = []
last_ward = last_zone = last_cause = None
extra_id = 154  # ids for extra locations listed under one MCG Sr. No.
for r in rows:
    sr, ward, zone, name, gps, landmark, cause = r[0], r[1], r[2], r[5], r[6], r[7], r[8]
    if not any([sr, ward, name, gps]):
        continue
    recs.append(dict(sr=sr, ward=ward, zone=zone, name=name, gps=gps, landmark=landmark, cause=cause))

# --- structural fixes for merged cells ---
by_sr = {}
out = []
i = 0
while i < len(recs):
    r = recs[i]
    if r["sr"] == "79":                       # merged location cell with 78
        p = by_sr["78"]
        r.update(name=p["name"], gps=p["gps"], cause=p["cause"])
        log(79, "all", "(blank, merged cell)", "copied from 78",
            "Sr. 78 and 79 share one merged location cell in the PDF; possible duplicate")
    if r["sr"] == "96":                       # merged gps/cause with 95
        p = by_sr["95"]
        r.update(gps=p["gps"], cause=p["cause"])
        log(96, "latitude/longitude/cause", "(blank, merged cell)", "copied from 95",
            "Sr. 95 (Sector-28) and 96 (Sheeba Apartment) share merged GPS and cause cells")
    if r["sr"] == "117":                      # 2 locations under one Sr. No.
        nxt = recs[i + 1]
        r["cause"] = nxt["cause"]
        nxt.update(sr=str(extra_id), ward=r["ward"], zone=r["zone"])
        log(extra_id, "hotspot_id", "117 (2nd location)", f"assigned {extra_id}",
            "PDF lists 2 locations under Sr. No. 117 (ward 29)")
        extra_id += 1
    if r["sr"] == "124":                      # 3 locations under one Sr. No.
        b, c = recs[i + 1], recs[i + 2]
        ward, zone, cause = b["ward"], b["zone"], b["cause"]
        r.update(ward=ward, zone=zone, cause=cause)
        for x in (b, c):
            x.update(sr=str(extra_id), ward=ward, zone=zone, cause=cause)
            log(extra_id, "hotspot_id", "124 (extra location)", f"assigned {extra_id}",
                "PDF lists 3 locations under Sr. No. 124 (ward 32)")
            extra_id += 1
    if r["sr"] in MISSING_GPS and not r["gps"]:
        r["gps"] = MISSING_GPS[r["sr"]]
    by_sr[r["sr"]] = r
    out.append(r)
    i += 1

# --- coordinate parsing & fixes ---
FIXES = {  # id: (lat, lon, note)  — clear typos with an unambiguous correction
    5:   (28.5157057, 77.072096, "lat 88.x typo; same point as Sr. 4 (Dundahera)"),
    52:  (28.41879, 77.04498, "lon 77.4498 missing a 0 (South City II is ~77.05)"),
    53:  (28.41970, 77.048418, "lon 77.48418 missing a 0"),
    54:  (28.41970, 77.048418, "lon 77.48418 missing a 0"),
    85:  (28.441702, 77.071894, "lon 73.x typo (Ardee City is ~77.07)"),
    86:  (28.44183, 77.082482, "lon 77.82482 missing a 0 (Wazirabad is ~77.08)"),
    122: (28.4646027, 77.0221146, "lat 289.x typo; same point as Sr. 120"),
    142: (28.4831172, 77.016437, "lon 77.16437 missing a 0 (Sector 5 is ~77.02)"),
    152: (28.474647, 77.029829, "lon 777.x typo"),
}
NULLS = {
    18: "28.31278,77.01087 lies ~20 km south of Bajghera / outside MCG area; no safe correction",
    76: "'28.247N,77.855E' is not in Gurugram; no safe correction",
}
MULTI = {41: "2 points given", 48: "3 points given"}

LAT_RANGE, LON_RANGE = (28.33, 28.56), (76.90, 77.16)

final = []
for r in out:
    hid = int(r["sr"])
    nums = [float(x) for x in re.findall(r"\d+\.\d+", r["gps"].replace(" 66", "66").replace(" 9", "9"))]
    lat = lon = None
    if len(nums) >= 2:
        lat, lon = nums[0], nums[1]
    if hid in MULTI:
        log(hid, "latitude/longitude", r["gps"], "kept first point", MULTI[hid])
    if hid in FIXES:
        lat, lon, note = FIXES[hid]
        log(hid, "latitude/longitude", r["gps"], f"corrected to {lat}, {lon}", note)
    if hid in NULLS:
        log(hid, "latitude/longitude", r["gps"], "set to blank", NULLS[hid])
        lat = lon = None
    if lat is not None and not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]):
        raise SystemExit(f"unhandled out-of-range coord {hid}: {lat},{lon}")
    cause = r["cause"]
    if cause in ("Critical point", "Normal point"):
        log(hid, "waterlogging_cause", cause, "kept as-is",
            "Zone 3 (wards 27, 31, 35, 36) gives a severity label instead of a cause")
    final.append(dict(hotspot_id=hid, hotspot_name=r["name"], latitude=lat, longitude=lon,
                      ward=int(r["ward"]), zone=int(r["zone"]), waterlogging_cause=cause))

# duplicate coordinate check
seen = {}
for f in final:
    if f["latitude"] is None: continue
    k = (round(f["latitude"], 5), round(f["longitude"], 5))
    if k in seen:
        log(f["hotspot_id"], "latitude/longitude", f"{k[0]}, {k[1]}", "kept",
            f"identical coordinates to hotspot {seen[k]}")
    else:
        seen[k] = f["hotspot_id"]

final.sort(key=lambda x: x["hotspot_id"])
with open(OUT, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(final[0].keys()))
    w.writeheader()
    w.writerows(final)
issues.sort(key=lambda x: x["hotspot_id"])
with open(LOG, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(issues[0].keys()))
    w.writeheader()
    w.writerows(issues)
print(len(final), "rows;", len(issues), "issues logged")
