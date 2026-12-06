"""
flood_engine.inference: load the trained models and score hotspot flood risk.

Nothing here retrains anything. The engine loads:
  models/isolation_forest_{imerg,era5}.joblib       trained Isolation Forests
  config/hazard_model_{imerg,era5}_config.json      features, thresholds, weights, anomaly reference quantiles
  config/risk_engine_config.json                     vulnerability floor, warning matrix, actions
  data/hotspots/hotspot_vulnerability.csv            static vulnerability (155 hotspots)
  data/mappings/weather_unit_mapping.csv             hotspot -> IMERG x ERA5 weather unit (IMERG source)
  data/mappings/era5_hotspot_grid_mapping.csv        hotspot -> ERA5 cell (ERA5 source)

Scores are relative severity scales. They are NOT probabilities of waterlogging.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

DEFAULT_ROOT = Path(os.environ.get("FLOOD_ENGINE_ROOT", Path(__file__).resolve().parents[2]))
UNAVAILABLE = "unavailable_missing_weather"


def _ramp(x, lo, hi):
    return np.clip((np.asarray(x, float) - lo) / (hi - lo), 0.0, 1.0)


class FloodRiskEngine:
    """source='imerg' (primary; IMERG rainfall + ERA5-Land soil moisture) or 'era5' (ERA5-Land only, comparison)."""

    def __init__(self, source: str = "imerg", root: str | Path | None = None):
        if source not in ("imerg", "era5"):
            raise ValueError("source must be 'imerg' or 'era5'")
        self.source = source
        self.root = Path(root) if root else DEFAULT_ROOT
        r = self.root
        self.cfg = json.loads((r / f"config/hazard_model_{source}_config.json").read_text())
        self.model = joblib.load(r / f"models/isolation_forest_{source}.joblib")
        self.risk_cfg = json.loads((r / "config/risk_engine_config.json").read_text())
        self.features = self.cfg["if_features"]
        self.log1p = self.cfg.get("log1p") or self.cfg.get("log1p_features")
        q = self.cfg.get("anomaly_reference_quantiles") or self.cfg.get("anomaly_score_reference_quantiles")
        self.ref_q = np.asarray(q, float)
        self.weights = self.cfg["rain_weights"]
        self.wet_floor = float(self.cfg["wetness_floor"])
        self.bands = [tuple(b) for b in self.cfg["bands"]]
        if source == "imerg":
            self.T = {k: float(v) for k, v in self.cfg["thresholds"].items()}
            self.rain_col = "rain_1h_mm"
        else:  # ERA5 config stores thresholds per component
            h = self.cfg["hazard"]
            self.T = dict(int_lo=h["intensity"]["lo"], int_hi=h["intensity"]["hi"],
                          acc_lo=h["accumulation"]["lo"], acc_hi=h["accumulation"]["hi"],
                          wet_lo=h["wetness"]["lo"], wet_hi=h["wetness"]["hi"],
                          gate_lo=h["anomaly"]["wet_lo"], gate_hi=h["anomaly"]["wet_hi"])
            self.rain_col = "rainfall_mm"
        # hotspots + mapping
        self.vuln = pd.read_csv(r / "data/hotspots/hotspot_vulnerability.csv")
        mp = "data/mappings/weather_unit_mapping.csv" if source == "imerg" else "data/mappings/era5_hotspot_grid_mapping.csv"
        m = pd.read_csv(r / mp)
        dlat = 0.05 - (m.hotspot_lat - m.grid_lat).abs()
        dlon = 0.05 - (m.hotspot_lon - m.grid_lon).abs()
        m["near_cell_edge"] = np.minimum(dlat * 111.32, dlon * 111.32 * np.cos(np.radians(m.hotspot_lat))) < 0.5
        self.mapping = m[["hotspot_id", "weather_grid_id", "near_cell_edge"]]
        v = self.vuln
        v = v.assign(V=v.static_vulnerability_index,
                     V_lo=np.where(v.cause_unknown == 1, v.index_lower_if_cause_unknown, v.static_vulnerability_index),
                     V_hi=np.where(v.cause_unknown == 1, v.index_upper_if_cause_unknown, v.static_vulnerability_index))
        self._hot = v[v.V.notna()].merge(self.mapping, on="hotspot_id", how="inner")
        self._q = np.asarray(self.risk_cfg["vulnerability_tier_thresholds"], float)

    # ------------------------------------------------------------------ features
    def build_features(self, hourly: pd.DataFrame, unit_col: str = "weather_grid_id") -> pd.DataFrame:
        """Rolling, leakage-safe features from an HOURLY series per weather unit.

        hourly columns: unit_col, timestamp_utc (start of hour H), rain_1h_mm (rain in [H, H+1)),
        soil_moisture (state at H), and for IMERG also max_30min_rate_mm_h.
        Returns one row per unit and prediction_time_utc = H + 1 h. Every window must be complete
        (168 h of history for the 7-day total), otherwise that feature is NaN and hazard is 'unavailable'.
        Missing hours must be present as NaN rows (reindex to an hourly grid first); never fill them with 0.
        """
        out = []
        for uid, g in hourly.sort_values([unit_col, "timestamp_utc"]).groupby(unit_col):
            g = g.reset_index(drop=True)
            ts = pd.to_datetime(g.timestamp_utc, utc=True)
            full = pd.date_range(ts.min(), ts.max(), freq="h")
            g = g.drop(columns="timestamp_utc").set_index(ts).reindex(full)    # missing hours -> NaN rows, never 0
            g.index.name = "timestamp_utc"; g = g.reset_index()
            r = g.rain_1h_mm.astype(float)
            f = pd.DataFrame({unit_col: uid, "timestamp_utc": g.timestamp_utc,
                              "prediction_time_utc": g.timestamp_utc + pd.Timedelta(hours=1),
                              self.rain_col: r, "soil_moisture": g.soil_moisture.astype(float)})
            for col, n in {"rain_3h_mm": 3, "rain_6h_mm": 6, "rain_24h_mm": 24, "rain_48h_mm": 48, "rain_7d_mm": 168}.items():
                f[col] = r.rolling(n, min_periods=n).sum()
            f["rain_max_1h_24h_mm"] = r.rolling(24, min_periods=24).max()
            if self.source == "imerg":
                f["peak_30min_rate_3h_mm_h"] = g.max_30min_rate_mm_h.astype(float).rolling(3, min_periods=3).max()
            out.append(f)
        return pd.concat(out, ignore_index=True)

    def unit_hourly(self, rain_by_cell: pd.DataFrame, soil_by_cell: pd.DataFrame) -> pd.DataFrame:
        """IMERG source: combine hourly rainfall per IMERG cell with soil moisture per ERA5 cell into the
        13 weather units used by the model.
        rain_by_cell : imerg_cell_id, timestamp_utc (hour start), rain_1h_mm, max_30min_rate_mm_h
        soil_by_cell : era5_cell_id, timestamp_utc (hour start), soil_moisture
        (For live use, put forecast/nowcast rainfall in rain_by_cell; see INTEGRATION.md.)"""
        if self.source != "imerg":
            raise ValueError("unit_hourly() is for the IMERG engine; the ERA5 engine works per ERA5 cell directly")
        units = pd.read_csv(self.root / "data/mappings/weather_unit_mapping.csv")[["weather_grid_id", "imerg_cell_id", "era5_cell_id"]].drop_duplicates()
        r = rain_by_cell.assign(timestamp_utc=pd.to_datetime(rain_by_cell.timestamp_utc, utc=True))
        s = soil_by_cell.assign(timestamp_utc=pd.to_datetime(soil_by_cell.timestamp_utc, utc=True))
        return units.merge(r, on="imerg_cell_id").merge(s, on=["era5_cell_id", "timestamp_utc"], how="left")

    # ------------------------------------------------------------------ hazard
    def anomaly_percentile(self, feats: pd.DataFrame) -> np.ndarray:
        """Isolation Forest score -> percentile vs the 2023-25 training distribution (0..1). NaN if inputs missing."""
        ok = feats[self.features].notna().all(axis=1).to_numpy()
        pct = np.full(len(feats), np.nan)
        if ok.any():
            X = feats.loc[ok, self.features].astype(float).copy()
            for c in self.log1p:
                X[c] = np.log1p(X[c].clip(lower=0))
            raw = -self.model.score_samples(X)
            pct[ok] = np.interp(raw, self.ref_q, np.linspace(0, 1, len(self.ref_q)))
        return pct

    def hazard(self, feats: pd.DataFrame) -> pd.DataFrame:
        """Hazard index 0-100 and band for each row. Rows with missing inputs -> NaN / 'unavailable_missing_weather'."""
        T, w = self.T, self.weights
        a = self.anomaly_percentile(feats)
        c = pd.DataFrame(index=feats.index)
        c["anomaly_pct_vs_2023_25"] = a
        c["c_intensity"] = _ramp(feats.rain_3h_mm, T["int_lo"], T["int_hi"])
        c["c_accumulation"] = _ramp(feats.rain_24h_mm, T["acc_lo"], T["acc_hi"])
        c["c_wetness"] = _ramp(feats.soil_moisture, T["wet_lo"], T["wet_hi"])
        c["c_anomaly_wet"] = _ramp(np.nan_to_num(a), 0.90, 1.0) * _ramp(feats.rain_24h_mm, T["gate_lo"], T["gate_hi"])
        H = 100 * (w["intensity"] * c.c_intensity + w["accumulation"] * c.c_accumulation + w["anomaly"] * c.c_anomaly_wet) \
            * (self.wet_floor + (1 - self.wet_floor) * c.c_wetness)
        missing = np.isnan(a)
        c["hazard_index"] = np.where(missing, np.nan, H.round(2))
        band = np.full(len(c), UNAVAILABLE, dtype=object)
        for lo, hi, name in self.bands:
            band[(~missing) & (H >= lo) & (H < hi)] = name
        c["hazard_band"] = band
        return pd.concat([feats, c], axis=1)

    # ------------------------------------------------------------------ risk
    def _tier(self, V):
        q = self._q
        return np.select([V < q[0], V < q[1], V < q[2]], ["Q1", "Q2", "Q3"], "Q4")

    def _warn(self, bands, tiers):
        M = self.risk_cfg["warning_matrix"]
        return np.array([M[b][t] if b in M else "UNAVAILABLE" for b, t in zip(bands, tiers)], dtype=object)

    def risk(self, hz: pd.DataFrame, unit_col: str = "weather_grid_id") -> pd.DataFrame:
        """Hotspot-level risk from unit-level hazard rows (output of hazard()).
        Only the 131 hotspots with verified coordinates are scored; see unscored_hotspots()."""
        R = self._hot.merge(hz.rename(columns={unit_col: "weather_grid_id"}), on="weather_grid_id", how="inner")
        fl = self.risk_cfg["vuln_floor"]
        fac = lambda v: fl + (1 - fl) * v / 100
        R["risk_score"] = (R.hazard_index * fac(R.V)).round(2)
        R["risk_score_lo"] = (R.hazard_index * fac(R.V_lo)).round(2)
        R["risk_score_hi"] = (R.hazard_index * fac(R.V_hi)).round(2)
        R["warning_level"] = self._warn(R.hazard_band, self._tier(R.V))
        R["warning_level_upper"] = self._warn(R.hazard_band, self._tier(R.V_hi))
        R["recommended_action"] = R.warning_level.map(self.risk_cfg["operational_actions"]).fillna("Weather data missing: no automated assessment.")
        flags = []
        for i, r in R.iterrows():
            f = []
            if r.near_cell_edge: f.append("near_weather_cell_edge")
            if r.vulnerability_status == "scored_cause_unknown": f.append("vulnerability_cause_unknown_range")
            if r.rank_stability == "unstable": f.append("vulnerability_rank_unstable")
            dfl = r.get("data_flag", r.get("hazard_data_flag", "ok"))
            if isinstance(dfl, str) and dfl not in ("ok", ""): f.append(f"weather_qc:{dfl}")
            if r.hazard_band == UNAVAILABLE: f.append("hazard_unavailable")
            flags.append(";".join(f))
        R["uncertainty_flags"] = flags
        R["hazard_source"] = self.source
        cols = ["hotspot_id", "hotspot_name_clean", "ward", "zone", "weather_grid_id", "prediction_time_utc",
                "hazard_index", "hazard_band", "V", "risk_score", "risk_score_lo", "risk_score_hi",
                "warning_level", "warning_level_upper", "recommended_action", "uncertainty_flags", "hazard_source"]
        return R[[c for c in cols if c in R.columns]]

    def unscored_hotspots(self) -> pd.DataFrame:
        v = self.vuln
        return v[v.static_vulnerability_index.isna()][["hotspot_id", "hotspot_name_clean", "ward", "zone", "vulnerability_status"]]

    # ------------------------------------------------------------------ historical replay
    def stored_features(self) -> pd.DataFrame:
        if self.source == "imerg":
            f = pd.read_csv(self.root / "data/weather/imerg/imerg_features_unit.csv.gz", parse_dates=["prediction_time_utc", "timestamp_utc"])
            return f.rename(columns={"weather_unit_id": "weather_grid_id"})
        f = pd.read_csv(self.root / "data/weather/era5/weather_features_grid.csv.gz", parse_dates=["prediction_time_utc", "timestamp_utc"])
        f["data_flag"] = np.where(f.qc_flag.fillna("").eq(""), "ok", f.qc_flag)
        return f

    def replay(self, date_ist: str, feats: pd.DataFrame | None = None):
        """Replay one IST calendar day from stored historical features.
        Returns (hourly hotspot risk, per-hotspot daily peak)."""
        f = self.stored_features() if feats is None else feats
        d = f.prediction_time_utc.dt.tz_convert("Asia/Kolkata").dt.date.astype(str)
        day = f[d == date_ist]
        if day.empty:
            raise ValueError(f"no stored weather for {date_ist} (available: Jun-Sep 2023-2026, IST)")
        hourly = self.risk(self.hazard(day.reset_index(drop=True)))
        order = {k: i for i, k in enumerate(self.risk_cfg["warning_levels"] + ["UNAVAILABLE"])}
        hourly["_lvl"] = hourly.warning_level.map(order)
        peak = (hourly.sort_values(["hotspot_id", "_lvl", "risk_score"]).groupby("hotspot_id").tail(1)
                .drop(columns="_lvl").sort_values("risk_score", ascending=False).reset_index(drop=True))
        return hourly.drop(columns="_lvl"), peak
