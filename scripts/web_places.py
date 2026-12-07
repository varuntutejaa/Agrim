"""Build the browser's Gurugram place index from an Overture Places GeoJSON extract."""
import argparse
import json
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ROOT / "web/public/layers"
MIN_CONFIDENCE = 0.60


def clean(value):
    return " ".join((value or "").split())


def make_index(features, district):
    rows = {}
    sources = set()
    for feature in features:
        props = feature["properties"]
        names = props.get("names") or {}
        name = clean(names.get("primary"))
        confidence = props.get("confidence") or 0
        upstream = {s["dataset"] for s in props.get("sources") or []}
        # Keep the subset distributed under CDLA Permissive 2.0 or CC0.
        if not name or len(name) > 125 or confidence < MIN_CONFIDENCE or "Foursquare" in upstream:
            continue
        if props.get("operating_status") in ("permanently_closed", "temporarily_closed"):
            continue
        lon, lat = feature["geometry"]["coordinates"]
        if not district.covers(Point(lon, lat)):
            continue
        address = next(iter(props.get("addresses") or []), {})
        label = clean(address.get("freeform") or address.get("locality"))[:140]
        aliases = sorted({
            clean(alias) for language, alias in (names.get("common") or {}).items()
            if language.split("-")[0] in ("en", "hi") and alias and clean(alias) != name
        })
        row = [name, round(lat, 6), round(lon, 6), label, round(confidence, 3)]
        if aliases:
            row.append(aliases)
        # Preserve different branches while collapsing small variations on a pin.
        key = name.casefold(), round(lat, 4), round(lon, 4)
        if key not in rows or row[4] > rows[key][4]:
            rows[key] = row
        sources.update(upstream)
    return sorted(rows.values(), key=lambda row: (row[0].casefold(), row[1], row[2])), sorted(sources)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geojson", type=Path)
    parser.add_argument("--release", required=True, help="Overture release used for the extract")
    args = parser.parse_args()

    boundary = json.loads((LAYERS / "gurugram_district.geojson").read_text())
    district = prep(shape(boundary["features"][0]["geometry"]))
    features = json.loads(args.geojson.read_text())["features"]
    rows, sources = make_index(features, district)
    if not rows:
        raise SystemExit("No places matched the Gurugram district.")
    dest = LAYERS / "gurugram_places.json"
    meta = {
        "provider": "Overture Maps Foundation",
        "release": args.release,
        "sources": sources,
        "licences": [
            "https://cdla.dev/permissive-2-0/",
            "https://creativecommons.org/publicdomain/zero/1.0/",
        ],
    }
    with dest.open("w", encoding="utf-8") as out:
        out.write('{"meta":' + json.dumps(meta) + ',"places":[\n')
        for i, row in enumerate(rows):
            if i:
                out.write(",\n")
            out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
        out.write("\n]}\n")
    print(f"Wrote {len(rows):,} places to {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
