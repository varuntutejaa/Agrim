"""The places a field crew can pick on the Field Report form.

Run from the repo root:
    python -m pipeline.field_locations

Merges Agrim's hotspots (data/hotspots.csv) with the news-named places in
dataset_build/locations_geocoded.csv (if present), keeping only places with
coordinates, and writes data/field/locations.csv (committed; the API reads it).
New places reported from the field go to a review list first and are added
only when an officer approves them (stored by the API, not in this file).
"""
import csv

from pipeline.config import DATA_DIR, HOTSPOTS_CSV, ROOT

OUT = DATA_DIR / "field" / "locations.csv"
NEWS = ROOT / "dataset_build" / "locations_geocoded.csv"
FIELDS = ["location_id", "name", "lat", "lon", "kind", "source", "geocode_status"]


def main():
    rows, seen = [], set()
    with HOTSPOTS_CSV.open(newline="") as f:
        for h in csv.DictReader(f):
            if h["lat"] and h["lon"]:
                rows.append({"location_id": h["id"], "name": h["name"], "lat": h["lat"], "lon": h["lon"],
                             "kind": h.get("location_kind", ""), "source": "Agrim hotspot",
                             "geocode_status": "verified" if h.get("verified", "").lower() == "yes" else "unverified pin"})
                seen.add(h["id"])
    if NEWS.exists():
        with NEWS.open(newline="") as f:
            for r in csv.DictReader(f):
                if r["location_id"] in seen or not (r.get("lat") and r.get("lon")):
                    continue
                rows.append({"location_id": r["location_id"], "name": r["name"], "lat": r["lat"], "lon": r["lon"],
                             "kind": r.get("location_kind", ""), "source": "named in news reports",
                             "geocode_status": r.get("geocode_status", "")})
                seen.add(r["location_id"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} places to {OUT}")


if __name__ == "__main__":
    main()
