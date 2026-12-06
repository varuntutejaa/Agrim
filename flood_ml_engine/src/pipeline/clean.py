import re, math
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


d = pd.read_csv(ROOT / "data/hotspots/hotspots_master.csv")
log = pd.read_csv(ROOT / "results/data_quality/hotspots_data_issues.csv")

LAT, LON = (28.33, 28.56), (76.90, 77.16)   # MCG / Gurugram bounding box
NEAR_M = 50                                  # near-duplicate radius (metres)

# ---------------- text standardisation ----------------
SPELL = {
    r"\blaying\b": "lying", r"\bstrom\b": "storm", r"\boccures\b": "occurs",
    r"\blooging\b": "logging", r"\bdain\b": "drain", r"\bpuposed\b": "proposed",
    r"\bdiffferent\b": "different", r"\btopographoical\b": "topographical",
    r"\bcontivity\b": "connectivity", r"\bde silting\b": "de-silting",
    r"\bfornt\b": "front", r"\bplam\b": "Palam", r"\bapratment\b": "Apartment",
    r"\bappartment\b": "Apartment", r"\bmarcket\b": "market", r"\bmian\b": "main",
    r"\btoyta\b": "Toyota", r"\bsoshant\b": "Sushant", r"\bmacdy\b": "McDonald's",
    r"\bjubli\b": "Jubilee", r"\binfront\b": "In front",
}
def fix_spelling(s):
    out = s
    for pat, rep in SPELL.items():
        out = re.sub(pat, rep, out, flags=re.I)
    out = re.sub(r"\s+,", ",", out)
    out = re.sub(r"\s+", " ", out).strip().rstrip(",").strip()
    return out

def clean_name(s):
    s = fix_spelling(s)
    s = re.sub(r"\bSec\b\.?\s*-?\s*", "Sector ", s, flags=re.I)
    s = re.sub(r"\bsector\s*-\s*", "Sector ", s, flags=re.I)
    s = re.sub(r"\bSector-(\w)", r"Sector \1", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip().rstrip(",.").strip()
    return s[0].upper() + s[1:] if s else s

def clean_cause(s):
    s = fix_spelling(s)
    s = re.sub(r"^low lying area$", "Low lying area", s, flags=re.I)
    s = re.sub(r"^low lying area and silt in drains$", "Low lying area and silt in drains", s, flags=re.I)
    s = s.rstrip(".,").strip()
    return s[0].upper() + s[1:] if s else s

# multi-label cause categories (for the ML model)
CATS = [
    ("low_lying",        r"low[\s-]*l[yaei]+ing|road level|deeper than|level is low|uneven"),
    ("silted_drain",     r"silt|de-?silt|cleaning"),
    ("drain_blockage",   r"block|hurdle|telecom"),
    ("no_drainage",      r"no (master|storm|sewer)|no provision|non functional|sewer line"),
    ("gmda_drain_overflow", r"gmda.*(overflow|backflow|blockage)|overflow of main gmda|bandh overflow|master line"),
    ("external_runoff",  r"runoff|water comes from|accumulates? to this point|green belt"),
]
SEVERITY = {"Critical point", "Normal point"}

def categories(c):
    if c in SEVERITY:
        return ""
    cats = [k for k, p in CATS if re.search(p, c, re.I)]
    return ";".join(cats) if cats else "other"

d["hotspot_name_clean"] = d.hotspot_name.map(clean_name)
d["waterlogging_cause_clean"] = d.waterlogging_cause.map(clean_cause)
d["cause_category"] = d.waterlogging_cause_clean.map(categories)
d["severity_label"] = d.waterlogging_cause.where(d.waterlogging_cause.isin(SEVERITY), "")

# ---------------- checks ----------------
notes = {i: [] for i in d.hotspot_id}
def note(i, msg): notes[i].append(msg)

# 1. missing coordinates
d["flag_missing_gps"] = d.latitude.isna() | d.longitude.isna()
for i in d.loc[d.flag_missing_gps, "hotspot_id"]:
    raw = log[(log.hotspot_id == i) & (log.action == "set to blank")].original_value
    note(i, f"Missing GPS (PDF value '{raw.iloc[0] if len(raw) else ''}' unusable): needs a field or map lookup")

# 2. invalid / corrected / ambiguous coordinates
in_box = d.latitude.between(*LAT) & d.longitude.between(*LON)
d["flag_invalid_gps"] = ~d.flag_missing_gps & ~in_box
corr = log[log.action.str.startswith("corrected")]
d["flag_gps_corrected"] = d.hotspot_id.isin(corr.hotspot_id)
for _, r in corr.iterrows():
    note(r.hotspot_id, f"GPS typo auto-corrected from '{r.original_value}' ({r.note}): verify")
multi = log[log.action == "kept first point"]
d["flag_gps_multi_point"] = d.hotspot_id.isin(multi.hotspot_id)
for _, r in multi.iterrows():
    note(r.hotspot_id, f"PDF gives {r.note.split()[0]} GPS points; first kept: confirm which point to use")
# low-precision coordinates (<4 decimals ≈ >10 m uncertainty)
def decimals(x):
    s = repr(x)
    return len(s.split(".")[1]) if "." in s else 0
lowp = ~d.flag_missing_gps & ((d.latitude.map(decimals) < 4) | (d.longitude.map(decimals) < 4))
d["flag_low_precision_gps"] = lowp
for i in d.loc[lowp, "hotspot_id"]:
    note(i, "Low-precision GPS (fewer than 4 decimals, roughly 10 m or worse)")

# 3. duplicates
def hav(a, b, c, e):
    R = 6371000
    p1, p2 = math.radians(a), math.radians(c)
    dp, dl = p2 - p1, math.radians(e - b)
    h = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.asin(math.sqrt(h))

g = d.dropna(subset=["latitude", "longitude"]).reset_index(drop=True)
d["duplicate_group"] = ""
d["flag_exact_duplicate"] = False
d["flag_duplicate_coords"] = False
d["flag_near_duplicate"] = False
pairs = []
for a in range(len(g)):
    for b in range(a + 1, len(g)):
        ra, rb = g.loc[a], g.loc[b]
        dist = hav(ra.latitude, ra.longitude, rb.latitude, rb.longitude)
        same_name = ra.hotspot_name_clean.lower() == rb.hotspot_name_clean.lower()
        if dist < 0.5 and same_name:
            kind = "exact_duplicate"
        elif dist < 0.5:
            kind = "duplicate_coords"
        elif dist <= NEAR_M:
            kind = "near_duplicate"
        else:
            continue
        pairs.append((ra.hotspot_id, rb.hotspot_id, kind, round(dist, 1)))

# group ids via union-find so 3+ way clusters share one label
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        x = parent[x]
    return x
for a, b, *_ in pairs:
    parent[find(a)] = find(b)
groups = {}
for a, b, *_ in pairs:
    groups.setdefault(find(a), set()).update([a, b])
gid = {}
for n, members in enumerate(sorted(groups.values(), key=min), 1):
    for m in members:
        gid[m] = f"D{n:02d}"
d["duplicate_group"] = d.hotspot_id.map(gid).fillna("")

for a, b, kind, dist in pairs:
    col = f"flag_{kind}"
    d.loc[d.hotspot_id.isin([a, b]), col] = True
    msg = {"exact_duplicate": f"Same name and coordinates as #{{o}}: likely a repeated entry",
           "duplicate_coords": f"Identical coordinates to #{{o}} but a different name: check whether GPS was copy-pasted",
           "near_duplicate": f"Within {dist} m of #{{o}}"}[kind]
    note(a, msg.format(o=b)); note(b, msg.format(o=a))

# name duplicates with different coords
nm = d.groupby(d.hotspot_name_clean.str.lower()).hotspot_id.apply(list)
d["flag_duplicate_name"] = False
for name, ids in nm.items():
    if len(ids) > 1:
        sub = d[d.hotspot_id.isin(ids)]
        if sub[["latitude", "longitude"]].drop_duplicates().shape[0] > 1:
            d.loc[d.hotspot_id.isin(ids), "flag_duplicate_name"] = True
            for i in ids:
                note(i, f"Same name as #{', #'.join(str(x) for x in ids if x != i)} at a different location: add landmark to disambiguate")

# merged-cell rows from the PDF
for i, other in [(79, 78), (96, 95)]:
    note(i, f"PDF merged this row's cells with #{other}: values copied, confirm the real location")
d["flag_merged_cell"] = d.hotspot_id.isin([79, 96])

# 4. missing causes
d["flag_missing_cause"] = d.waterlogging_cause.isna() | (d.waterlogging_cause.str.strip() == "") \
                          | d.waterlogging_cause.isin(SEVERITY)
for i in d.loc[d.flag_missing_cause, "hotspot_id"]:
    note(i, "No cause given (PDF only has severity 'Critical/Normal point'): cause needed")
d["flag_uncategorised_cause"] = d.cause_category.eq("other")
for i in d.loc[d.flag_uncategorised_cause, "hotspot_id"]:
    note(i, "Cause did not match any standard category: review")

# 5. inconsistent text
d["flag_text_standardised"] = (d.hotspot_name != d.hotspot_name_clean) | \
                              (d.waterlogging_cause != d.waterlogging_cause_clean)
# generic names that don't identify a location on their own
generic = d.hotspot_name_clean.str.fullmatch(r"(Sector \w+|Sector-?\d+\w?)", case=False)
d["flag_vague_name"] = generic
for i in d.loc[generic, "hotspot_id"]:
    note(i, "Name is only a sector number: add landmark")

flag_cols = [c for c in d.columns if c.startswith("flag_") and c != "flag_text_standardised"]
d["needs_review"] = d[flag_cols].any(axis=1)
d["review_notes"] = d.hotspot_id.map(lambda i: " | ".join(dict.fromkeys(notes[i])))

cols = ["hotspot_id", "hotspot_name", "hotspot_name_clean", "latitude", "longitude", "ward", "zone",
        "waterlogging_cause", "waterlogging_cause_clean", "cause_category", "severity_label",
        "needs_review", "review_notes", "duplicate_group",
        "flag_missing_gps", "flag_invalid_gps", "flag_gps_corrected", "flag_gps_multi_point",
        "flag_low_precision_gps", "flag_exact_duplicate", "flag_duplicate_coords",
        "flag_near_duplicate", "flag_duplicate_name", "flag_merged_cell",
        "flag_missing_cause", "flag_uncategorised_cause", "flag_vague_name", "flag_text_standardised"]
d[cols].to_csv(ROOT / "data/hotspots/hotspots_clean.csv", index=False)

# summary
print("rows", len(d), "| needs_review", d.needs_review.sum())
for c in cols:
    if c.startswith("flag_"):
        print(f"{c:28s} {int(d[c].sum()):4d}  {list(d.loc[d[c], 'hotspot_id'])[:40]}")
print("\npairs:")
for p in pairs: print(p)
print("\ncategory counts:")
print(d.cause_category.str.split(";").explode().value_counts().to_string())
