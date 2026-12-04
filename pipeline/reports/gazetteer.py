"""Place names -> hotspot ids: names, aliases, common spellings and Hindi forms.

Run from the repo root to (re)write data/reports/gazetteer.csv:
    python -m pipeline.reports.gazetteer

match(place_text) -> (hotspot_id, confidence) or (None, 0.0):
  1. exact match of the normalised text to a name or alias
  2. a whole alias contained in the text ("Hero Honda Chowk underpass near Sector 33")
  3. fuzzy match (rapidfuzz ratio >= 90), only if any numbers agree exactly,
     so "Sector 5" never matches "Sector 56"
Broad aliases (a 29 km expressway, a name shared with a Delhi locality) match
with lower confidence. Places that match nothing are counted in
data/reports/unmatched_places.csv: possible new hotspots, never dropped silently.

Every alias below is hand-added by the team (hand_added=yes in the CSV); the
hotspot names themselves come from data/hotspots.csv.
"""
import csv
import re
import unicodedata
from collections import Counter

from pipeline.config import DATA_DIR, HOTSPOTS_CSV

REPORTS_DIR = DATA_DIR / "reports"
GAZETTEER_CSV = REPORTS_DIR / "gazetteer.csv"
UNMATCHED_CSV = REPORTS_DIR / "unmatched_places.csv"
FUZZY_MIN = 90
BROAD = 0.6          # confidence for broad aliases
CONTAINED = 0.9      # alias found inside a longer place text

# (alias, lang, confidence). Hand-added; extend as new spellings turn up.
ALIASES: dict[str, list[tuple[str, str, float]]] = {
    "H001": [("Narsinghpur", "en", 1.0), ("Narasinghpur", "en", 1.0), ("Narsingpur", "en", 1.0),
             ("Narsinghpur service road", "en", 1.0), ("Narsinghpur service lane", "en", 1.0),
             ("NH-48 service lane near Narsinghpur", "en", 1.0), ("नरसिंहपुर", "hi", 1.0)],
    "H002": [("Hero Honda", "en", 1.0), ("HH Chowk", "en", 1.0), ("Hero Honda Chowk underpass", "en", 1.0),
             ("Hero Honda flyover", "en", 1.0), ("हीरो होंडा चौक", "hi", 1.0), ("हीरो होंडा", "hi", 1.0)],
    "H003": [("Subash Chowk", "en", 1.0), ("Subhas Chowk", "en", 1.0), ("Subhash Chowk underpass", "en", 1.0),
             ("सुभाष चौक", "hi", 1.0)],
    "H004": [("Rajiv Chowk underpass", "en", 1.0), ("राजीव चौक", "hi", 1.0)],
    "H005": [("Sohna Rd", "en", 1.0), ("सोहना रोड", "hi", 1.0)],
    "H006": [("Sector 56", "en", 0.8), ("सेक्टर 56", "hi", 0.8)],
    "H007": [("Golf Course Extension", "en", 1.0), ("GCER", "en", 1.0), ("Golf Course Ext Road", "en", 1.0),
             ("गोल्फ कोर्स एक्सटेंशन रोड", "hi", 1.0)],
    "H008": [("उद्योग विहार", "hi", 1.0)],
    "H009": [("Old Delhi Road", "en", 1.0), ("Old Gurgaon Road", "en", 1.0), ("Old Delhi-Gurgaon Road", "en", 1.0),
             ("Old Delhi-Gurugram Road", "en", 1.0), ("ओल्ड दिल्ली रोड", "hi", 1.0), ("पुरानी दिल्ली रोड", "hi", 1.0)],
    "H010": [("Dwarka Expressway service lane", "en", 1.0), ("Dwarka Expressway", "en", BROAD),
             ("Sector 104", "en", 0.8), ("द्वारका एक्सप्रेसवे", "hi", BROAD)],
    "H011": [("महावीर चौक", "hi", 1.0)],
    "H012": [("सेक्टर 15", "hi", 1.0)],
    "H013": [("सेक्टर 39", "hi", 1.0)],
    "H014": [("Islampur village", "en", 1.0), ("इस्लामपुर", "hi", 1.0)],
    "H015": [("सिविल लाइंस", "hi", 1.0)],
    "H016": [("पटेल नगर", "hi", 1.0)],
    "H017": [("सेक्टर 5", "hi", 1.0)],
    "H018": [("राजेंद्र पार्क", "hi", 1.0)],
    "H019": [("सूरत नगर", "hi", 1.0)],
    "H020": [("Wazirabad", "en", BROAD), ("वजीराबाद", "hi", BROAD)],   # also a Delhi locality
    "H021": [("Sushant Lok Phase 1", "en", 1.0), ("Sushant Lok 1", "en", 1.0), ("सुशांत लोक", "hi", 1.0)],
}

_NUKTA = str.maketrans({"़": ""})


def normalise(s: str) -> str:
    """Lower case, no punctuation, single spaces; 'Sector-56' -> 'sector 56'; Hindi nukta dropped."""
    s = unicodedata.normalize("NFC", s or "").translate(_NUKTA).lower()
    s = re.sub(r"\b(rd)\b", "road", s)
    s = re.sub(r"\bchauk\b", "chowk", s)
    s = re.sub(r"\bgurgaon\b", "gurugram", s)
    s = re.sub(r"[^\w\s]", " ", s)          # \w keeps Devanagari letters and matras
    return re.sub(r"\s+", " ", s).strip()


def _numbers(s: str) -> set[str]:
    return set(re.findall(r"\d+", s))


def entries() -> list[dict]:
    with HOTSPOTS_CSV.open(newline="") as f:
        hotspots = list(csv.DictReader(f))
    out = []
    for h in hotspots:
        out.append({"hotspot_id": h["id"], "hotspot_name": h["name"], "alias": h["name"], "lang": "en",
                    "hand_added": "no", "confidence": 1.0})
        for alias, lang, conf in ALIASES.get(h["id"], []):
            out.append({"hotspot_id": h["id"], "hotspot_name": h["name"], "alias": alias, "lang": lang,
                        "hand_added": "yes", "confidence": conf})
    return out


_cache: dict = {}


def _index():
    if "idx" not in _cache:
        rows = entries()
        _cache["idx"] = {normalise(r["alias"]): r for r in rows}
    return _cache["idx"]


def match(place_text: str) -> tuple[str | None, float]:
    """(hotspot_id, confidence 0-1) for a place mentioned in a report, or (None, 0)."""
    from rapidfuzz import fuzz, process
    idx = _index()
    q = normalise(place_text)
    if not q:
        return None, 0.0
    if q in idx:
        return idx[q]["hotspot_id"], float(idx[q]["confidence"])
    # A whole alias inside a longer text; the longest wins (more specific).
    best = None
    for alias, r in idx.items():
        if len(alias) >= 5 and re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", q) and _numbers(alias) <= _numbers(q):
            if _numbers(q) - _numbers(alias) and _numbers(alias):
                continue          # "sector 5" inside "sector 5 and 56": ambiguous numbers, skip
            if best is None or len(alias) > len(best[0]):
                best = (alias, r)
    if best:
        return best[1]["hotspot_id"], round(float(best[1]["confidence"]) * CONTAINED, 2)
    hit = process.extractOne(q, list(idx), scorer=fuzz.ratio, score_cutoff=FUZZY_MIN)
    if hit and _numbers(hit[0]) == _numbers(q):
        r = idx[hit[0]]
        return r["hotspot_id"], round(float(r["confidence"]) * hit[1] / 100, 2)
    return None, 0.0


def record_unmatched(places: list[str]):
    """Add unmatched place names to data/reports/unmatched_places.csv (counts accumulate)."""
    counts = Counter()
    if UNMATCHED_CSV.exists():
        with UNMATCHED_CSV.open(newline="") as f:
            for r in csv.DictReader(f):
                counts[r["place"]] += int(r["count"])
    counts.update(p.strip() for p in places if p and p.strip())
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with UNMATCHED_CSV.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["place", "count"])
        for place, n in counts.most_common():
            w.writerow([place, n])


def main():
    rows = entries()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with GAZETTEER_CSV.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} names and aliases for {len({r['hotspot_id'] for r in rows})} hotspots to {GAZETTEER_CSV}")


if __name__ == "__main__":
    main()
