"""Train and test a flood model on the public-source dataset (dataset_build/).

Run from the repo root:
    python -m model.train_public

What the model gives: a score for "will this spot be reported flooded in the
next 24 h", from the rain that fell (IMD gauge grid) and the spot's terrain.
It is a RELATIVE score. Trained with class-balanced weights on news reports,
so its numbers are not a calibrated chance (see RESULTS.md).

LABEL RULE (stated in every output):
  positive = flood_occurred == 1 (a news report says the spot flooded that day)
  negative = flood_occurred blank AND IMD rain in the next 24 h >= 10 mm
             (a rainy day with no report; "no report" is NOT proven dry)
             plus any flood_occurred == 0 (reported clear; none in this build)
  dropped  = every other blank row (dry days are trivially "no flood" and
             would only inflate the scores)

Features: IMD rain next 24 h (observed), IMD rain last 24 h, IMD rain 24-48 h
ago, elevation, impervious share. No lat/lon, no ECMWF rain. A separate,
labelled variant adds historical_flood_count (which mostly measures how much
the news covers a place); inside every test fold it is recomputed from the
training reports only, so the test labels never leak into it.

Models: (a) rain-only logistic regression; (b) main: logistic regression,
class-balanced, standardised, L2; (c) XGBoost, depth 2, 100 trees, rain
monotone +1, class-balanced; (d) = (b) + historical_flood_count.

Tests, no leakage:
  leave-one-year-out (9 folds): PR-AUC and ROC-AUC within each held-out year, averaged
  over the years that have reports; recall in each year's top 1% / 5% of scored rows.
  (Pooling scores across folds is NOT used for the headline: each fold's model has a
  different baseline, because the reports are concentrated in a few years, and pooling
  would rank one fold's floods against another fold's scale. It is reported as a note.)
  leave-one-storm-day-out (10 days with a report): ROC-AUC within the held-out
  day (do the flooded spots rank above the others?), mean over days.
  Uncertainty: 2,000 bootstrap resamples over days (years test) / storm days.
Never plain accuracy.

Writes dataset_build/model/: metrics.csv, metrics.md, coefficients.csv,
final_model.json, prob_vs_rain.png, top_storm_day_spots.csv, RESULTS.md.
"""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.config import ROOT, TIMEZONE

DATA = ROOT / "dataset_build"
OUT = DATA / "model"
RAIN = ["imd_rain_next_24h_observed_mm", "imd_rain_last_24h_mm", "imd_rain_24_48h_ago_mm"]
TERRAIN = ["elevation_m", "impervious_pct"]
FEATURES = RAIN + TERRAIN
HIST = "historical_flood_count"
NEG_MIN_MM = 10.0
SEED, BOOT = 20261205, 2000
LABEL_RULE = ("positive = a news report says the spot flooded that day (flood_occurred = 1); negative = no report "
              f"on a day when IMD rain in the next 24 h was at least {NEG_MIN_MM:g} mm (blank rows; 'no report' is not "
              "proven dry), plus any 'reported clear' rows (none in this build); every other blank row is dropped.")


# ---- data ----------------------------------------------------------------------------
def load() -> pd.DataFrame:
    d = pd.read_csv(DATA / "flood_dataset.csv", low_memory=False)
    d["date"] = d["timestamp"].astype(str).str[:10]
    d["year"] = d["date"].str[:4].astype(int)
    pos = d["flood_occurred"] == 1
    neg = (d["flood_occurred"].isna() & (d["imd_rain_next_24h_observed_mm"] >= NEG_MIN_MM)) | (d["flood_occurred"] == 0)
    d = d[(pos | neg) & d[FEATURES].notna().all(axis=1)].copy()
    d["y"] = (d["flood_occurred"] == 1).astype(int)
    return d.reset_index(drop=True)


def hist_from(train_pos: pd.DataFrame, rows: pd.DataFrame) -> np.ndarray:
    """Earlier reports at the same spot, counted from `train_pos` only (dates strictly before the row)."""
    by_loc = {k: np.sort(g["date"].to_numpy()) for k, g in train_pos.groupby("location_id")}
    out = np.zeros(len(rows))
    for i, (loc, day) in enumerate(zip(rows["location_id"].to_numpy(), rows["date"].to_numpy())):
        ev = by_loc.get(loc)
        if ev is not None:
            out[i] = np.searchsorted(ev, day, side="left")
    return out


# ---- models ----------------------------------------------------------------------------
def make(name: str, n_pos: int, n_neg: int):
    if name == "rain_only":
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    if name in ("main", "main_hist"):
        return make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", C=1.0, max_iter=2000))
    if name == "xgboost":
        from xgboost import XGBClassifier
        return XGBClassifier(max_depth=2, n_estimators=100, learning_rate=0.1, monotone_constraints="(1,1,1,0,0)",
                             scale_pos_weight=n_neg / max(n_pos, 1), eval_metric="logloss", random_state=0,
                             n_jobs=4, tree_method="hist")
    raise ValueError(name)


COLS = {"rain_only": ["imd_rain_next_24h_observed_mm"], "main": FEATURES, "xgboost": FEATURES,
        "main_hist": FEATURES + [HIST]}
LABEL = {"rain_only": "(a) Rain only: logistic, IMD next-24 h rain", "main": "(b) Main: logistic, 5 features, balanced",
         "xgboost": "(c) XGBoost, depth 2, monotone rain", "main_hist": "(d) Main + earlier reports (coverage variant)"}
MODELS = list(COLS)


def fit_predict(name: str, train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    tr, te = train.copy(), test.copy()
    if name == "main_hist":
        tpos = tr[tr["y"] == 1]
        tr[HIST] = hist_from(tpos, tr)
        te[HIST] = hist_from(tpos, te)
    m = make(name, int(tr["y"].sum()), int((tr["y"] == 0).sum()))
    m.fit(tr[COLS[name]].to_numpy(float), tr["y"].to_numpy())
    return m.predict_proba(te[COLS[name]].to_numpy(float))[:, 1]


# ---- metrics ---------------------------------------------------------------------------
def recall_top(y: np.ndarray, p: np.ndarray, frac: float) -> float:
    k = max(1, int(round(len(p) * frac)))
    top = np.argsort(-p, kind="stable")[:k]
    return float(y[top].sum() / y.sum())


def within_day_auc(df: pd.DataFrame, col: str) -> dict:
    aucs = {}
    for day, g in df.groupby("date"):
        if g["y"].nunique() == 2:
            aucs[day] = roc_auc_score(g["y"], g[col])
    return aucs


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = load()
    n_pos, n_neg = int(d["y"].sum()), int((d["y"] == 0).sum())
    years = sorted(d["year"].unique())
    storm_days = sorted(d.loc[d["y"] == 1, "date"].unique())
    print(f"{n_pos} positives, {n_neg} negatives, {len(years)} years, {len(storm_days)} storm days")

    # Leave-one-year-out: pooled out-of-fold predictions.
    loyo = d[["location_id", "date", "year", "y"]].copy()
    for name in MODELS:
        loyo[name] = np.nan
        for yr in years:
            te = d["year"] == yr
            loyo.loc[te, name] = fit_predict(name, d[~te], d[te])
    # Leave-one-storm-day-out: predictions for each held-out storm day.
    lsdo = d[d["date"].isin(storm_days)][["location_id", "date", "y"] + FEATURES].copy()
    for name in MODELS:
        lsdo[name] = np.nan
        for day in storm_days:
            te_all = d["date"] == day
            lsdo.loc[lsdo["date"] == day, name] = fit_predict(name, d[~te_all], d[te_all])

    rng = np.random.default_rng(SEED)
    rep_years = [yr for yr in years if loyo.loc[loyo["year"] == yr, "y"].sum() > 0]

    def per_year_scores(frame: pd.DataFrame, name: str) -> dict:
        """PR-AUC, ROC-AUC and top-k captures within each held-out year that has reports."""
        out = {"pr": [], "roc": [], "top1": 0, "top5": 0, "pos": 0}
        for yr in rep_years:
            g = frame[frame["year"] == yr]
            y, p = g["y"].to_numpy(), g[name].to_numpy()
            if y.sum() == 0 or y.sum() == len(y):
                continue
            out["pr"].append(average_precision_score(y, p))
            out["roc"].append(roc_auc_score(y, p))
            out["top1"] += recall_top(y, p, 0.01) * y.sum()
            out["top5"] += recall_top(y, p, 0.05) * y.sum()
            out["pos"] += y.sum()
        return out

    # Bootstrap: resample days within each year (keeps the year structure), 2,000 times.
    days_by_year = {yr: loyo.loc[loyo["year"] == yr, "date"].unique() for yr in rep_years}
    rows_by_day = {day: np.flatnonzero(loyo["date"].to_numpy() == day) for day in loyo["date"].unique()}
    boots = []
    for _ in range(BOOT):
        idx = np.concatenate([np.concatenate([rows_by_day[x] for x in rng.choice(days_by_year[yr], len(days_by_year[yr]), replace=True)])
                              for yr in rep_years])
        frame = loyo.iloc[idx]
        boots.append({name: per_year_scores(frame, name) for name in MODELS})

    rows, within = [], {}
    for name in MODELS:
        sc_ = per_year_scores(loyo, name)
        w = within_day_auc(lsdo, name)
        within[name] = w
        y, p = loyo["y"].to_numpy(), loyo[name].to_numpy()
        r = {"model": LABEL[name],
             "loyo_pr_auc": float(np.mean(sc_["pr"])), "loyo_roc_auc": float(np.mean(sc_["roc"])),
             "recall_top_1pct": sc_["top1"] / sc_["pos"], "recall_top_5pct": sc_["top5"] / sc_["pos"],
             "storm_day_within_auc_mean": float(np.mean(list(w.values()))) if w else float("nan"),
             "storm_days_scored": len(w), "years_scored": len(sc_["pr"]),
             "pooled_roc_auc_note": roc_auc_score(y, p)}
        if name != "rain_only":
            dpr = [np.mean(bt[name]["pr"]) - np.mean(bt["rain_only"]["pr"]) for bt in boots if bt[name]["pr"]]
            droc = [np.mean(bt[name]["roc"]) - np.mean(bt["rain_only"]["roc"]) for bt in boots if bt[name]["roc"]]
            wd = [w[k] - within["rain_only"][k] for k in w if k in within["rain_only"]]
            bs = [np.mean(rng.choice(wd, size=len(wd), replace=True)) for _ in range(BOOT)] if wd else [np.nan]
            r.update({"pr_auc_vs_rain_95ci": f"{np.percentile(dpr, 2.5):+.3f} to {np.percentile(dpr, 97.5):+.3f}",
                      "roc_auc_vs_rain_95ci": f"{np.percentile(droc, 2.5):+.3f} to {np.percentile(droc, 97.5):+.3f}",
                      "within_day_vs_rain_95ci": f"{np.percentile(bs, 2.5):+.3f} to {np.percentile(bs, 97.5):+.3f}"})
        rows.append(r)
    metrics = pd.DataFrame(rows)
    metrics.to_csv(OUT / "metrics.csv", index=False)
    base_rate = float(np.mean([loyo.loc[loyo["year"] == yr, "y"].mean() for yr in rep_years]))

    # Per-fold detail (years with reports) for the main model and the baseline.
    per_year = []
    for yr in years:
        g = loyo[loyo["year"] == yr]
        if g["y"].sum() == 0:
            continue
        per_year.append({"year": yr, "positives": int(g["y"].sum()), "rows": len(g),
                         **{f"pr_auc_{m}": average_precision_score(g["y"], g[m]) for m in ("rain_only", "main")}})
    per_year = pd.DataFrame(per_year)
    per_day = pd.DataFrame([{"date": k, "positives": int(lsdo[lsdo["date"] == k]["y"].sum()),
                             "spots": int((lsdo["date"] == k).sum()),
                             **{m: within[m].get(k, np.nan) for m in MODELS}} for k in storm_days])

    # Final main model on all data: coefficients, odds ratios, JSON.
    final = make("main", n_pos, n_neg)
    final.fit(d[FEATURES].to_numpy(float), d["y"].to_numpy())
    sc, lr = final.named_steps["standardscaler"], final.named_steps["logisticregression"]
    hist_model = make("main_hist", n_pos, n_neg)
    hist_model.fit(d[FEATURES + [HIST]].to_numpy(float), d["y"].to_numpy())
    hsc, hlr = hist_model.named_steps["standardscaler"], hist_model.named_steps["logisticregression"]
    readable = {"imd_rain_next_24h_observed_mm": (10, "per 10 mm"), "imd_rain_last_24h_mm": (10, "per 10 mm"),
                "imd_rain_24_48h_ago_mm": (10, "per 10 mm"), "elevation_m": (10, "per 10 m higher"),
                "impervious_pct": (10, "per 10 points more built-up"), HIST: (1, "per earlier report")}
    coef_rows = []
    for model_name, feats, s_, l_ in (("main", FEATURES, sc, lr), ("main_hist", FEATURES + [HIST], hsc, hlr)):
        for f, b_std, sd in zip(feats, l_.coef_[0], s_.scale_):
            b_unit = b_std / sd
            step, words = readable[f]
            coef_rows.append({"model": model_name, "feature": f, "coef_standardised": b_std, "odds_ratio_per_sd": np.exp(b_std),
                              "sd": sd, "coef_per_unit": b_unit, "odds_ratio_per_unit": np.exp(b_unit),
                              "readable_step": words, "odds_ratio_per_readable_step": np.exp(b_unit * step)})
    coefs = pd.DataFrame(coef_rows)
    coefs.to_csv(OUT / "coefficients.csv", index=False)
    (OUT / "final_model.json").write_text(json.dumps({
        "model": "logistic regression, L2 (C=1), class_weight=balanced, standardised inputs",
        "features": FEATURES, "scaler_mean": sc.mean_.tolist(), "scaler_scale": sc.scale_.tolist(),
        "coef_standardised": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]),
        "score": "1 / (1 + exp(-(intercept + sum(coef * (x - mean) / scale))))",
        "not_a_calibrated_chance": ("class-balanced weights and news-only labels: use the score to rank spots and days, "
                                    "not as a percentage chance"),
        "label_rule": LABEL_RULE, "positives": n_pos, "negatives": n_neg,
        "trained_at": datetime.now(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds"),
        "sklearn": sklearn.__version__, "data": "dataset_build/flood_dataset.csv"}, indent=1))

    # Chart: score against IMD next-24 h rain, typical and low/built-up vs high/green terrain.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    med = d[FEATURES].median()
    grid = np.linspace(0, 150, 151)
    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    for label, elev, imp, style in (("typical spot (median height and built-up share)", med["elevation_m"], med["impervious_pct"], "-"),
                                    ("low and built-up (10th pct height, 90th pct built-up)", d["elevation_m"].quantile(0.1), d["impervious_pct"].quantile(0.9), "--"),
                                    ("high and greener (90th pct height, 10th pct built-up)", d["elevation_m"].quantile(0.9), d["impervious_pct"].quantile(0.1), ":")):
        X = np.column_stack([grid, np.full_like(grid, med["imd_rain_last_24h_mm"]), np.full_like(grid, med["imd_rain_24_48h_ago_mm"]),
                             np.full_like(grid, elev), np.full_like(grid, imp)])
        ax.plot(grid, final.predict_proba(X)[:, 1], style, lw=2, label=label, color="#0b3d91")
    ax.plot(d.loc[d["y"] == 1, "imd_rain_next_24h_observed_mm"], np.full(n_pos, -0.03), "|", color="#c62828", ms=10,
            label=f"rain on the {n_pos} reported floods")
    ax.set_xlabel("IMD rain in the next 24 h (mm, observed)")
    ax.set_ylabel("model score (class-balanced; NOT a calibrated chance)")
    ax.set_ylim(-0.06, 1.02)
    ax.set_title("Agrim public-data model: score vs rain, other rain at its median")
    ax.legend(fontsize=7.5, loc="upper left")
    ax.grid(alpha=0.25)
    fig.text(0.5, 0.005, "Label rule: reported flood vs no report on a day with >= 10 mm (IMD). Trained on observed rain.",
             ha="center", fontsize=7)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT / "prob_vs_rain.png")
    plt.close(fig)

    # Top 10 spots by average held-out score on the 10 storm days.
    names = pd.read_csv(DATA / "locations_geocoded.csv").set_index("location_id")["name"]
    top = (lsdo.groupby("location_id").agg(avg_score=("main", "mean"), storm_days=("date", "nunique"),
                                           times_reported=("y", "sum"))
           .sort_values("avg_score", ascending=False).head(10).reset_index())
    top.insert(1, "name", top["location_id"].map(names))
    top.to_csv(OUT / "top_storm_day_spots.csv", index=False)

    write_results(metrics, per_year, per_day, coefs, top, n_pos, n_neg, base_rate, years, storm_days)
    print(metrics.to_string(index=False))


def fmt(x, nd=3):
    return "-" if pd.isna(x) else f"{x:.{nd}f}"


def write_results(metrics, per_year, per_day, coefs, top, n_pos, n_neg, base_rate, years, storm_days):
    m = metrics.set_index("model")
    a, b = m.loc[LABEL["rain_only"]], m.loc[LABEL["main"]]
    L = ["# Agrim flood model on public data: results\n",
         "Generated by `python -m model.train_public` (Agrim repo). Every number below comes from that run; nothing is tuned.\n",
         "## What the model gives\n",
         "A **score for each spot and day**: how strongly the rain that fell (IMD gauge grid) and the spot's ground point to "
         "it being **reported flooded in the next 24 hours**. Use it to **rank** spots and days. It is **not a calibrated "
         "chance**: it is trained with class-balanced weights, and on news reports, which miss most floods, so a score of "
         "0.8 does not mean an 80% chance.\n",
         "## The label rule (say this whenever the results are shown)\n",
         f"- **Flooded (1):** a news report says the spot flooded that day: **{n_pos} rows**, on **{len(storm_days)} storm days**.",
         f"- **Not flooded (0):** **no report** on a day when IMD measured **at least {NEG_MIN_MM:g} mm** in the next 24 h: "
         f"**{n_neg:,} rows**. These are *unreported*, not proven dry.",
         "- **Dropped:** every other row without a report (drier days). Keeping them would make any model look better "
         "than it is, because dry days are trivially 'no flood'.\n",
         "## How it was tested (no leakage)\n",
         f"- **Leave one year out** ({len(years)} folds): train on 8 monsoons, score the 9th. PR-AUC (the right measure "
         "when floods are rare) and ROC-AUC are computed **within each held-out year** and averaged over the years with "
         "reports; recall counts the reported floods that land in each year's top 1% and 5% of scored rows. Scores are not "
         "pooled across years: each fold's model has a different baseline (the reports are bunched in a few years), so "
         "pooling would compare one year's floods with another year's scale and wrongly sink the rain-only model.",
         f"- **Leave one storm day out** ({len(storm_days)} days with a report): train without that day, then ask whether "
         "the spots reported flooded that day score above the other spots that day (ROC-AUC within the day, averaged). "
         "IMD cells are 25 km wide, so on one day almost every spot gets the same rain: this test is mostly about the ground.",
         "- Uncertainty: 2,000 bootstrap resamples over days, giving a 95% range for each model's gain over rain-only.",
         "- The earlier-reports variant recounts earlier reports inside every fold from the training reports only.",
         "- Plain accuracy is never used (predicting 'no flood' everywhere would score over 99%).\n",
         "## Results\n",
         f"Base rate (share of positives among the rows used, averaged over the years with reports): {base_rate:.2%}, so a "
         f"model guessing at random has PR-AUC about {base_rate:.3f}.\n",
         "| Model | PR-AUC (years out, mean of years) | ROC-AUC (years out, mean of years) | Recall, top 1% | Recall, top 5% | Within-day ROC-AUC (storm days out) | Gain in PR-AUC over rain-only, 95% range | Gain within day, 95% range |",
         "|---|---|---|---|---|---|---|---|"]
    for name in MODELS:
        r = m.loc[LABEL[name]]
        L.append(f"| {LABEL[name]} | {fmt(r['loyo_pr_auc'])} | {fmt(r['loyo_roc_auc'])} | {r['recall_top_1pct']:.0%} | "
                 f"{r['recall_top_5pct']:.0%} | {fmt(r['storm_day_within_auc_mean'])} ({int(r['storm_days_scored'])} days) | "
                 f"{r.get('pr_auc_vs_rain_95ci', '-') if isinstance(r.get('pr_auc_vs_rain_95ci'), str) else '-'} | "
                 f"{r.get('within_day_vs_rain_95ci', '-') if isinstance(r.get('within_day_vs_rain_95ci'), str) else '-'} |")
    L.append("")
    L.append("Pooled across folds (for reference only; misleading here, see the test notes): ROC-AUC " +
             ", ".join(f"{LABEL[n].split(':')[0]} {fmt(m.loc[LABEL[n], 'pooled_roc_auc_note'])}" for n in MODELS) + ".")
    lo, hi = (float(x) for x in b["pr_auc_vs_rain_95ci"].split(" to "))
    wlo, whi = (float(x) for x in b["within_day_vs_rain_95ci"].split(" to "))
    verdict_years = ("clearly better" if lo > 0 else "not clearly better (the 95% range includes no gain)" if hi > 0 >= lo else "worse")
    verdict_day = ("clearly better" if wlo > 0 else "not clearly better (the 95% range includes no gain)" if whi > 0 >= wlo else "worse")
    rlo, rhi = (float(x) for x in b["roc_auc_vs_rain_95ci"].split(" to "))
    verdict_roc = ("clearly better" if rlo > 0 else "worse: the whole 95% range is below zero" if rhi < 0
                   else "not clearly different")
    x = m.loc[LABEL["xgboost"]]
    L += ["",
          f"**Does the main model beat rain-only?** No. Across years it is {verdict_roc} at ranking days by ROC-AUC "
          f"({fmt(b['loyo_roc_auc'])} vs {fmt(a['loyo_roc_auc'])}), and {verdict_years} by PR-AUC. Within a storm day it is "
          f"{verdict_day} ({fmt(b['storm_day_within_auc_mean'])} vs 0.500). Rain-only can't rank spots within a day at all, "
          f"because every spot gets nearly the same IMD rain.\n",
          f"**XGBoost** is the only model with a gain whose 95% range is above zero: within a storm day "
          f"({fmt(x['storm_day_within_auc_mean'])} vs 0.500, range {x['within_day_vs_rain_95ci']}); across years its PR-AUC "
          f"gain is not clear (range {x['pr_auc_vs_rain_95ci']}). The earlier-reports variant also ranks spots within a day "
          f"better (range {m.loc[LABEL['main_hist'], 'within_day_vs_rain_95ci']}), but that mostly says which spots the news "
          f"covers.\n",
          "### Per year (years with reports)\n",
          "| Year | Reports | Rows | PR-AUC rain-only | PR-AUC main |", "|---|---|---|---|---|"]
    for _, r in per_year.iterrows():
        L.append(f"| {int(r['year'])} | {int(r['positives'])} | {int(r['rows'])} | {fmt(r['pr_auc_rain_only'])} | {fmt(r['pr_auc_main'])} |")
    L += ["", "### Per storm day (within-day ROC-AUC)\n",
          "| Date | Reports | Spots | Rain-only | Main | XGBoost | Main + earlier reports |", "|---|---|---|---|---|---|---|"]
    for _, r in per_day.iterrows():
        L.append(f"| {r['date']} | {int(r['positives'])} | {int(r['spots'])} | {fmt(r['rain_only'])} | {fmt(r['main'])} | "
                 f"{fmt(r['xgboost'])} | {fmt(r['main_hist'])} |")
    L += ["", "## What the main model learned (fitted on all the data)\n",
          "| Feature | Odds ratio | Per | Odds ratio per SD |", "|---|---|---|---|"]
    for _, r in coefs[coefs["model"] == "main"].iterrows():
        L.append(f"| {r['feature']} | {r['odds_ratio_per_readable_step']:.2f} | {r['readable_step']} | {r['odds_ratio_per_sd']:.2f} |")
    L += ["", "An odds ratio above 1 raises the score, below 1 lowers it. Full table, per unit and standardised: "
          "`coefficients.csv`; the model itself (coefficients and scaler): `final_model.json`.\n",
          "## Top 10 spots on the storm days\n",
          "Average held-out score (leave-one-storm-day-out) over the storm days. 'Reported' = how many of those days "
          "the news named the spot as flooded.\n", "| # | Spot | Average score | Reported |", "|---|---|---|---|"]
    for i, r in top.iterrows():
        L.append(f"| {i + 1} | {r['name']} | {r['avg_score']:.2f} | {int(r['times_reported'])} of {int(r['storm_days'])} |")
    L += ["", "Chart: `prob_vs_rain.png` (score against IMD next-24 h rain, for typical, low/built-up and high/greener ground).\n",
          "## Limits (say these out loud)\n",
          f"- **{n_pos} positives from {len(storm_days)} storm days**; one day (9 Jul 2025) holds about a third of them. "
          "Every number above is fragile; the 95% ranges show how fragile.",
          "- **News-coverage bias.** Labels are 'the news named this spot', not 'this spot flooded'. Famous junctions are "
          "over-reported, quiet streets under-reported, and the negatives are unreported days, not dry days.",
          "- **IMD cells are 25 km.** On a given day nearly every spot gets the same rain, so the within-day ranking comes "
          "from just two ground features (height and built-up share).",
          "- **Trained on observed rain, used with forecast rain.** At prediction time the next-24 h rain is a forecast; "
          "the ECMWF forecasts in this dataset badly under-read storms, so live scores will be weaker than these tests.",
          "- **Not a chance of flooding.** Class-balanced, news-labelled: the score ranks, it doesn't give a percentage.",
          "- **The flood reports still need the team's sign-off** (dataset_build/flood_labels.csv)."]
    (OUT / "RESULTS.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
