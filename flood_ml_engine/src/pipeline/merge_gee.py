import sys, numpy as np, pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)

GEO = ["elevation_m","slope_deg","mean_elev_250m","relative_elev_m","builtup_pct_250m","vegetation_pct_250m"]
m = pd.read_csv(ROOT / "data/hotspots/hotspots_enriched.csv", dtype={"geo_feature_source": "string", "geo_extraction_status": "string", "duplicate_group": "string", "review_notes": "string", "severity_label": "string"})
m["geo_feature_source"] = m["geo_feature_source"].fillna("")
g = pd.read_csv(sys.argv[1])
rep = []
def say(s): rep.append(s); print(s)

say(f"GEE rows: {len(g)}; columns: {list(g.columns)}")
say(f"GEE duplicate hotspot_id: {g.hotspot_id.duplicated().sum()}")
say(f"GEE missing values per column: {g.isna().sum().to_dict()}")
elig = set(m.loc[m.geo_extraction_eligible, "hotspot_id"])
gid = set(g.hotspot_id)
say(f"eligible={len(elig)}; in GEE={len(gid)}; eligible missing from GEE={sorted(elig-gid)}; GEE ids not eligible={sorted(gid-elig)}; GEE ids not in master={sorted(gid-set(m.hotspot_id))}")

# value checks
chk = {
 "elevation_m outside 150-350 m": ~g.elevation_m.between(150,350),
 "slope_deg outside 0-90": ~g.slope_deg.between(0,90),
 "mean_elev_250m outside 150-350": ~g.mean_elev_250m.between(150,350),
 "builtup_pct outside 0-100": ~g.builtup_pct_250m.between(0,100),
 "vegetation_pct outside 0-100": ~g.vegetation_pct_250m.between(0,100),
 "builtup+veg > 100": (g.builtup_pct_250m + g.vegetation_pct_250m) > 100 + 1e-6,
 "non-finite values": ~np.isfinite(g[GEO]).all(axis=1),
}
for k, v in chk.items(): say(f"{k}: {int(v.sum())} {list(g.loc[v,'hotspot_id'])}")
diff = (g.elevation_m - g.mean_elev_250m - g.relative_elev_m).abs()
say(f"relative_elev = elevation - mean: max abs error {diff.max():.2e}; rows with error >1e-6: {int((diff>1e-6).sum())}")

# merge (fill only eligible rows; never touch excluded rows)
before_cols = list(m.columns)
gi = g.set_index("hotspot_id")
mask = m.hotspot_id.isin(gid) & m.geo_extraction_eligible
for c in GEO:
    m.loc[mask, c] = m.loc[mask, "hotspot_id"].map(gi[c]).values
m.loc[mask, "geo_feature_source"] = "Google Earth Engine: USGS/SRTMGL1_003 (2000, 30 m) + ESA/WorldCover/v200 (2021, 10 m)"
full = mask & m[GEO].notna().all(axis=1)
m.loc[full, "geo_extraction_status"] = "extracted"
m.loc[mask & ~full, "geo_extraction_status"] = "partial"
m.loc[m.geo_extraction_eligible & ~m.hotspot_id.isin(gid), "geo_extraction_status"] = "failed_not_returned_by_gee"
# local-route pixel-count columns are not produced by GEE: keep empty, documented
# plausibility notes (not corrections)
m["geo_qc_notes"] = ""
def note(ids, txt):
    for i in ids:
        j = m.index[m.hotspot_id == i][0]
        m.at[j, "geo_qc_notes"] = (m.at[j, "geo_qc_notes"] + " | " if m.at[j, "geo_qc_notes"] else "") + txt
note(g.loc[g.slope_deg == 0, "hotspot_id"], "slope 0.0: flat to within SRTM 1 m quantisation")
note(g.loc[g.slope_deg > 10, "hotspot_id"], "slope >10 deg: unusual for Gurugram plain; likely a DSM artefact (building/flyover edge): verify")
note(g.loc[g.relative_elev_m.abs() > 8, "hotspot_id"], "|relative elevation| > 8 m: exceeds typical local relief; check for built-structure artefact")
note(g.loc[g.builtup_pct_250m < 25, "hotspot_id"], "built-up <25%: peri-urban / open land context")
dupvals = g[g.duplicated(GEO, keep=False)].sort_values(GEO[0])
say(f"rows with identical feature vectors: {list(dupvals.hotspot_id)}")
note(dupvals.hotspot_id, "identical features to another hotspot (same coordinates in source)")

assert len(m) == 155 and m.hotspot_id.is_unique and list(m.columns)[:len(before_cols)] == before_cols
excl = ~m.geo_extraction_eligible
assert m.loc[excl, GEO].isna().all().all()
m.to_csv(ROOT / "data/hotspots/hotspots_enriched_final.csv", index=False)
say(f"\nsaved hotspots_enriched_final.csv: {len(m)} rows, {len(m.columns)} cols")
say(m.geo_extraction_status.value_counts().to_string())
say("missing per geo column (all rows): " + str(m[GEO].isna().sum().to_dict()))

# descriptive stats
e = m.loc[full, GEO]
st = e.describe(percentiles=[.05,.25,.5,.75,.95]).T
st["skew"] = e.skew(); st["n_missing_of_131"] = 131 - e.count()
st.round(3).to_csv(ROOT / "results/geo/geo_feature_stats.csv")
print(st.round(2).to_string())
print("\nslope value counts top:", e.slope_deg.round(3).value_counts().head(6).to_dict())
print("relative elev <= -2:", int((e.relative_elev_m<=-2).sum()), " >= 2:", int((e.relative_elev_m>=2).sum()), " within ±2:", int((e.relative_elev_m.abs()<2).sum()))
print("slope < 2:", int((e.slope_deg<2).sum()))
print("builtup >= 80:", int((e.builtup_pct_250m>=80).sum()))
print(m.loc[m.geo_qc_notes!="", ["hotspot_id","hotspot_name_clean","geo_qc_notes"]].to_string(index=False))
# correlations by cause
f = m.loc[full]
for c in ["cause_low_lying","cause_silted_drain","cause_unknown"]:
    print(c, f.groupby(c).relative_elev_m.median().round(2).to_dict(), f.groupby(c).builtup_pct_250m.median().round(1).to_dict())
print(f.groupby("zone")[GEO].median().round(1).to_string())
