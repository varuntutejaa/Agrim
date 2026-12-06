# Dynamic rainfall hazard and combined risk engine: methodology

**Hybrid flood-risk system, Gurugram (MCG hotspot inventory).** Prepared 7 Dec 2026.
Builds on `STATIC_VULNERABILITY_METHODOLOGY.md` (static index) and `WEATHER_METADATA.md` (ERA5-Land features).

> **What these numbers are NOT**
> - **Anomaly scores** measure how unusual an hour's weather is compared with 2023–2025.
> - **The hazard index and risk score** are severity scales built from the documented assumptions below.
> - **None of them is a probability of waterlogging.** Nothing was fitted to flood outcomes, and no flood labels, accuracy, precision, recall or confidence probabilities were produced.
> - **Undocumented dates are unknown, not "no flood".**

| File | Purpose |
|---|---|
| `rainfall_hazard_model.py` | Part A (Isolation Forest) and Part B (hazard index) |
| `hazard_out/models/isolation_forest.joblib` | Trained Isolation Forest |
| `hazard_out/models/hazard_model_config.json` | Features; reference quantiles for scores and percentiles; all thresholds and weights |
| `hazard_out/hazard_scores_grid.csv` | 58,560 grid-hours: anomaly scores, historical percentiles, components, hazard index and band |
| `hazard_out/isolation_forest_sensitivity.csv`, `hazard_weight_sensitivity.csv`, `hazard_response_checks.csv` | Sensitivity analysis and response tests |
| `hazard_out/flood_event_hazard_comparison.csv`, `daily_hazard_citywide.csv`, `top_hazard_days_2026.csv`, `figures/hazard_2026_daily.png` | Comparison with documented events |
| `gee_imerg_event_extract.js`, `imerg_compare.py` | Part C: IMERG check, not yet run on real data |
| `risk_engine.py` | Part D |
| `risk_out/hotspot_risk_hourly.csv.gz` | 1,534,272 hotspot-hours |
| `risk_out/hotspot_risk_rankings.csv` | All 155 hotspots, with recommended actions |
| `risk_out/event_day_risk.csv`, `event_day_warning_summary.csv`, `risk_run_summary.json` | Event-day results |

---

## Part A: Isolation Forest rainfall-anomaly model

**Training unit:** unique ERA5-Land grid-hours (5 cells × 11,712 season hours = 58,560 rows), never the hotspot-hour table, which repeats each cell up to 58 times.

**Features (8):** hourly rainfall; 3, 6, 24, 48 and 168-hour totals; maximum hourly rainfall in the past 24 h; soil moisture. Rainfall features are log1p-transformed because they are heavily skewed. All features use only data available at the prediction time (verified by the leakage test in Phase 4).

**Chronological split:**

| Split | Grid-hours |
|---|---|
| Train: prediction hours June–September 2023–2025 | 43,920 |
| Hold-out: 2026 | 14,640 |

**Settings:** `n_estimators=300`, `max_samples=512`, `max_features=1.0`, `contamination='auto'`, `random_state=42`.

**Outputs:**
- `anomaly_score_raw` = −`score_samples` (higher means more unusual).
- `anomaly_pct_vs_2023_25`: the share of training hours with a lower raw score.
- `pct_<feature>`: the share of training hours with a *strictly lower* value. With this convention, 0 mm of rain is at the 0th percentile even though 39% of hours are dry.

**Direction of anomalies:** the Isolation Forest isn't directional, so it can also flag unusually *dry* states. In the 2026 hold-out, none of the top-1% most unusual hours were dry (less than 1 mm in 24 h). The hazard index uses only the *wet-side* anomaly anyway (Part B).

**Effective sample size:** the 5 cells are strongly correlated, so the effective sample is far smaller than 43,920 rows.

### Hyperparameter sensitivity (23 configurations)

**Grid:** n_estimators {100, 300, 600} × max_samples {256, 512, 2048} × max_features {0.5, 1.0}, plus 5 random seeds for the base settings.

| Metric | Range across configurations |
|---|---|
| Spearman ρ of 2026 scores vs base | 0.965 – 1.000 |
| Overlap (Jaccard) of the top-1% most unusual 2026 hours | 0.63 – 1.00 |
| Median day-rank of the 7 documented 2026 flood dates (daily max score among 122 days) | 0.73 – 0.80 |
| Documented 2026 dates in the top 10% of days | 1 of 7 in every configuration |

**Overall ranking** is stable. **Which hours count as the most extreme** depends moderately on the settings. Smaller ensembles (100 trees) vary most.

### Comparison with documented flood dates (descriptive only)

| | Raw anomaly score: day rank | Hazard index: day rank |
|---|---|---|
| 2026 out-of-sample dates (7) | 0.59 – 0.99 | 0.62 – 0.98 |
| Of which in the top 10% of days | 1 | 3 (28 Jul, 4 Aug, 7 Aug) |

**Dates ERA5-Land barely registers:** 4 Jul 2023, 24 Aug 2026 and 25 Aug 2026 rank low on both measures, because ERA5-Land has almost no rain on those days (see Part C). 9 Jul 2025 also falls short. ERA5 has about 10 mm against 133 mm reported, but its daily hazard still ranks 0.80, at the boundary of the moderate band.

**High-hazard days with no documented event:** the highest-hazard days of 2026 include **9 Jul** (172 mm in 24 h in ERA5), **5 Aug** and **6 Jul**. None of them is documented. These are *candidates for a targeted label search*, not false alarms. Absence from news coverage is not evidence of no waterlogging.

---

## Part B: Dynamic hazard index (0–100)

### Avoiding double counting

Spearman correlations among the rainfall features in the 2023–2026 data:

| Feature pair | ρ |
|---|---|
| 24-h maximum hourly vs 24-h total | 0.97 |
| 3-h vs 1-h | 0.89 |
| 6-h vs 3-h | 0.90 |
| 48-h vs 24-h | 0.90 |
| 7-day vs soil moisture | 0.85 |

The index therefore uses **one feature per physical idea**. The other features remain inside the Isolation Forest only.

| Component | Feature | Scale (linear ramp, clipped 0–1) | Reasoning |
|---|---|---|---|
| Intensity *I* | 3-h total | 0.5 mm → 15 mm | 0.5 mm is trace rain. 15 mm/3 h is about the 99.7th percentile of 2023–25 ERA5 hours. |
| Accumulation *A* | 24-h total | 2.5 mm → 64.5 mm | IMD "light rain" floor up to the IMD "heavy rain" threshold |
| Antecedent wetness *W* | soil moisture (0–7 cm) | 0.25 → 0.439 m³/m³ | Typical dry-season level up to ERA5-Land saturation for this soil |
| Wet-side anomaly *N* | Isolation Forest percentile × rain gate | percentile 0.90 → 1.00, times a 24-h rain ramp from 1 → 10 mm | Only the most unusual 10% of hours count, and only when it is actually raining |

### Formula

R = 0.45·I + 0.35·A + 0.20·N

**H = 100 · R · (0.6 + 0.4·W)**

- **Rain drives the score.** Wetness only scales it up, from ×0.6 for dry soil to ×1.0 at saturation. Wet soil without rain therefore can't produce hazard, which avoids counting soil moisture on top of rain it is already correlated with.
- **Bands:** none < 10 ≤ low < 25 ≤ moderate < 50 ≤ high < 75 ≤ severe.
- **Status:** every weight, threshold and band edge is a stated assumption, not a fitted value.

### Response checks (`hazard_response_checks.csv`, constructed inputs used as formula tests)

| Input | Hazard |
|---|---|
| Dry, soil 0.15 | 0 |
| Dry, soil saturated | 0 |
| Trace rain (0.2 mm / 3 h) | 0 |
| 2 mm / 3 h, 10 mm / 24 h | 15.3 |
| 8 mm / 3 h, 40 mm / 24 h | 57.3 |
| 15 mm / 3 h, 64.5 mm / 24 h, saturated | 100 |
| Same rain, dry soil (0.20) | 60 |

In the real data, the highest hazard in any hour with less than 1 mm in 24 h is **0.97**.

### Band distribution

| Band | 2026 hours | 2023–25 hours |
|---|---|---|
| None | 91.3% | 88.7% |
| Low | 4.2% | 6.3% |
| Moderate | 2.8% | 3.4% |
| High | 1.1% | 1.1% |
| Severe | 0.65% | 0.41% |

### Weight sensitivity (`hazard_weight_sensitivity.csv`)

| Change | Share of 2026 hours at moderate or worse |
|---|---|
| Base | 4.5% |
| Range across all variants | 3.9% – 5.3% |

Variants tested: swapping the intensity and accumulation weights; dropping the anomaly term; raising its weight to 0.35; a wetness floor of 0.4, 0.8 or 1.0; intensity upper bound 10 or 25 mm; accumulation upper bound 40 or 115.5 mm.

Rank correlation with the base stays at 0.99 or higher, but that figure is inflated by the many tied dry hours at 0. The share of hours at moderate or worse is the more informative measure.

---

## Part C: IMERG V07 event check (scripts ready, not yet run)

**`gee_imerg_event_extract.js`** extracts `NASA/GPM_L3/IMERG_V07` band `precipitation` only, for the 16 documented IST dates ±1 day. That is 144 half-hours per window, 5 IMERG cells, about 11,500 rows. Before you start the export it prints these checks:

| Check | What to expect |
|---|---|
| Band types | — |
| Native projection and transform | 0.1° grid |
| Timestamps | 30-minute spacing, starting on :00 and :30; `time_end − time_start` = 30 min |
| Image properties | — |
| Latest available image | IMERG's final, research-quality version is published about 3.5 months after the fact, so the Aug–Sep 2026 dates may be missing |
| Images per window | 144 |
| Non-null samples | Must be greater than 0 |

**Grid alignment:** IMERG cell edges are offset 0.05° from ERA5-Land's. Cells are mapped through the hotspots they contain, and cell positions come from each asset's own grid definition, with the fix from the ERA5 export.

**`imerg_compare.py`:**
- **Data checks:** interval length, half-hour coverage per window (gaps are reported, never filled), units (depth = rate × 0.5 h), and a plausibility limit of 250 mm/h.
- **Alignment:** builds hourly totals for [H:00, H+1) UTC and runs a lag scan of IMERG against ERA5 from −3 to +3 h, because the ERA5 timestamp convention couldn't be verified (the daily check export was empty).
- **Event comparison:** for each event and cell, compares daily totals, maximum 30-min rate and 1-h/3-h maxima, and peak times in IST, against ERA5 and the reported figures.

The script was tested on synthetic data for code correctness only. No IMERG values exist yet.

**Decision rule (stated in the report):** extend IMERG to all four seasons only if it covers the event windows **and** captures the short intense spells ERA5-Land misses, with plausible timing. The spells to check are 4 Jul 2023, 9 Jul 2025, 7 Jul 2026 and 24–25 Aug 2026.

---

## Part D: Combined risk engine

**Risk score = H × (0.4 + 0.6 · V/100)**, where V is the static vulnerability index.
- **No rain, no risk:** if H = 0, risk is 0 whatever V is.
- **Vulnerability scales hazard:** the most vulnerable hotspot gets the full hazard, and the least vulnerable gets 40% of it.

### Warning matrix (hazard band × vulnerability quartile; quartile cut points 50.3 / 59.3 / 70.2)

| Hazard \ V | Q1 | Q2 | Q3 | Q4 |
|---|---|---|---|---|
| none | GREEN | GREEN | GREEN | GREEN |
| low | GREEN | GREEN | GREEN | YELLOW |
| moderate | YELLOW | YELLOW | ORANGE | ORANGE |
| high | ORANGE | ORANGE | RED | RED |
| severe | RED | RED | RED | RED |

**High vulnerability alone never raises a warning.** Hazard *none* is GREEN for every hotspot, which the code checks with an assertion. With less than 1 mm of rain in 24 h, the highest risk score anywhere is 0.91.

### Actions for each warning level (assumption, to agree with MCG)

| Level | Action |
|---|---|
| **GREEN** | Routine operations |
| **YELLOW** | Watch: confirm pumps and crews are available, check inlets, monitor forecasts |
| **ORANGE** | Prepare: put a pump and crew at the hotspot, clear inlets, alert Traffic Police, ward JE/AE on call |
| **RED** | Respond: pumps running, team on site, traffic diversion, check GMDA trunk-drain status, ward advisory |

### How uncertainty is carried through, never hidden

| Situation | How it's handled |
|---|---|
| **24 hotspots with unverified or missing coordinates** | No score. Marked `not_assessable` with priority "data-fix first", and the action is GPS verification. |
| **13 hotspots with unknown cause** | Provisional risk, plus `risk_score_lo` and `risk_score_hi` from the vulnerability bounds, plus a precautionary `warning_level_upper`. Example: #113 Baraf Khana and #115 Women Hostel have 182 ORANGE+ hours as computed, but 583 at the upper bound. |
| **Hotspots within 500 m of a weather-cell edge** | `near_weather_cell_edge` flag, and an action to check the neighbouring cell |
| **Unstable vulnerability rank** | Flag carried on every row |
| **Weather data-quality flags** | Carried on every row |
| **Rainfall source** | Every row records that hazard comes from ERA5-Land, which underestimates short convective peaks |

### Rankings (`hotspot_risk_rankings.csv`, all 155 rows)

- **Ranking measure:** mean risk over all 2023–2026 season hours (relative exposure). The file also gives the 99th percentile and maximum risk, hours at ORANGE or worse, and hours at RED.
- **Priorities:**

| Priority | Hotspots |
|---|---|
| P1: top 20 | 20 |
| P2: ranks 21–59 | 39 |
| P3 | 59 |
| P2-provisional (cause unknown) | 13 |
| Data-fix first | 24 |

- **What the ranking reflects:** hotspots in the same ERA5 cell share identical hazard, so the ranking within a cell is the vulnerability ranking. Differences *between* cells reflect each cell's rainfall climate.
- **Top of the list:** Laxman Vihar Gali 72 (#126), the Surat Nagar galis, Rajendra Park, Old DLF Sector 14 and Maruti Kunj, all in old Gurugram's cell except Maruti Kunj.
- **Pre-monsoon actions for each hotspot** come from MCG's documented causes and the main vulnerability driver:
  - de-silting
  - blockage removal
  - building storm drains where none exist
  - GMDA trunk-drain coordination
  - intercepting runoff from upslope
  - sumps or pumps at low-lying points
  - a field survey where the cause is unknown

### Event days (descriptive, `event_day_warning_summary.csv`)

| Date | What the engine shows |
|---|---|
| 31 Jul 2025, 7 Aug 2026 | All 131 hotspots RED |
| 11 Aug 2024, 1 Sep 2025, 4 Aug 2026, 28 Jul 2026 | All hotspots ORANGE or RED |
| 4 Jul 2023, 24 Aug 2026, 25 Aug 2026 | All GREEN, because ERA5-Land has almost no rain on those days |

**Hotspots with a probable label on their documented date** (12 hotspot-days in total):

| Warning | Hotspots |
|---|---|
| ORANGE | 7 (#114, #154; #118, #129, #130, #156) |
| YELLOW | 1 (#119) |
| GREEN | 5 (#55, #56 on 4 Jul 2023; #6; #69, #108 on 9 Jul 2025) |

The GREEN cases coincide with days ERA5 under-represents. This describes coverage; it is not an accuracy figure.

---

## Limitations and next steps

1. **The rainfall input is the main weakness.** ERA5-Land misses or delays short convective spells, so the hazard index under-warns for exactly the events that flood colony lanes. Run the IMERG check (Part C) before tuning thresholds.
2. **Hazard is the same across each cell.** All hotspots in a cell (up to 58) share one hazard value. Differences between them come only from vulnerability.
3. **All weights, thresholds, bands and the warning matrix are assumptions.** They should be reviewed with MCG engineers and recalibrated once real incident records exist. The record sources are:
   - MCG complaint logs (Swachhta app, helpline 1800-180-1817, WhatsApp chatbot)
   - Traffic Police waterlogging logs
4. **The test-year comparison is small.** Seven documented 2026 dates is too few for any performance claim.
5. **Labels to collect next:**
   - Search 9 Jul 2026 and 5–6 Aug 2026 (undocumented high-hazard days)
   - Verify #150 (Sheetla Mandir Road) coordinates so the best-documented hotspot can be scored
