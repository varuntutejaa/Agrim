// The MCG flood-risk engine (flood_ml_engine/): the one source of flood risk on every page.
// Live: the engine's ERA5 model on forecast rain (ECMWF, GFS, ICON via Open-Meteo), GET /engine/live.
// Simulator: a historical storm replay on the IMERG satellite rain recorded then, GET /engine/at.
// Both answer in the same shape (api/engine_view.py), so every page shows them the same way.
// One warning scale: Low (Green), Moderate (Yellow), High (Orange), Severe (Red), and grey for
// "Information unavailable", which is never shown as safe.
import { useEffect, useState } from "react";
import { API_URL, fetchStored } from "./api";
import type { Lang } from "./i18n";
import { SIM_DATE, useSim } from "./sim";

export type Level = "GREEN" | "YELLOW" | "ORANGE" | "RED" | "UNAVAILABLE";
export type WindowKey = "next_24h" | "day_2";
export const WINDOWS: WindowKey[] = ["next_24h", "day_2"];
/** Most serious first: legends, counts and lists use this order. */
export const LEVELS: Level[] = ["RED", "ORANGE", "YELLOW", "GREEN", "UNAVAILABLE"];
export const RANK: Record<Level, number> = { UNAVAILABLE: -1, GREEN: 0, YELLOW: 1, ORANGE: 2, RED: 3 };

export type Text = { en: string; hi: string };
export type Reason = { code: string } & Text;
export type Rain = {
  min_mm: number | null; max_mm: number | null; peak_1h_mm: number | null; peak_hour: string | null;
  basis: "forecast" | "recorded"; source: string;
};
export type ModelRun = { level: Level; risk?: number | null; hazard?: number | null; peak_at?: string | null; hours?: number };
export type Details = {
  hazard?: number | null; hazard_band?: string; risk?: number | null; risk_lo?: number | null; risk_hi?: number | null;
  level_upper?: Level; level_max?: Level; peak_hour?: string | null; set_by?: string;
  V: number | null; tier: string | null; rank?: number | null; rank_stability?: string | null;
  profile: string | null; profile_text: Text | null; top_driver: string | null; cause: string | null;
  components?: { intensity: number | null; accumulation: number | null; anomaly: number | null; wetness: number | null; anomaly_pct: number | null };
  inputs?: { rain_3h_mm: number | null; rain_24h_mm: number | null; soil_moisture: number | null };
  model_inputs?: Record<string, number | null>;      // replay: every input the engine's anomaly model reads, at the hour used
  flags: string[]; unavailable?: string; models?: Record<string, ModelRun>;
};
export type Row = {
  hotspot_id: number; name: string; mcg_ids: string[]; ward: number | null; zone: number | null; level: Level;
  onset_at: string | null; peak_at: string | null; rain: Rain | null; reasons: Reason[]; details: Details;
};
export type Window = {
  start: string; end: string; counts: Record<Level, number>; provisional?: boolean; rain_max_mm: number | null; hotspots: Row[];
};
export type LevelMeta = { label: Text; advice: Text; action: string | null };
export type EngineView = {
  mode: "replay" | "forecast"; date: string; issued_at: string | null; available: boolean; stale: boolean;
  unavailable_reason?: string; source: string | null; fetched_at?: string | null; data_age_hours?: number | null;
  models?: Record<string, string>; engine_model: string; calibration?: { fit_years: number[]; built_at: string } | null;
  windows: Record<WindowKey, Window>; hotspots_total: number; assessable: number;
  levels: Record<Level, LevelMeta>; actions: Record<string, string>; vuln_floor: number; formula: string;
  caveats: string[]; disclaimer: string;
};

// --- How each level looks and reads (the same everywhere) -----------------------------------------
export const COLOR: Record<Level, string> = {
  RED: "#b91c1c", ORANGE: "#f97316", YELLOW: "#facc15", GREEN: "#16a34a", UNAVAILABLE: "#9ca3af",
};
/** The status plate class for a level (index.css). */
export const STATUS: Record<Level, string> = {
  RED: "status--severe", ORANGE: "status--high", YELLOW: "status--moderate", GREEN: "status--low", UNAVAILABLE: "status--na",
};
export const LABEL: Record<Level, Text> = {
  GREEN: { en: "Low risk", hi: "कम जोखिम" },
  YELLOW: { en: "Moderate risk", hi: "मध्यम जोखिम" },
  ORANGE: { en: "High risk", hi: "उच्च जोखिम" },
  RED: { en: "Severe risk", hi: "गंभीर जोखिम" },
  UNAVAILABLE: { en: "Information unavailable", hi: "जानकारी उपलब्ध नहीं" },
};
/** Short words for tight spaces (legends, counts). */
export const SHORT: Record<Level, Text> = {
  GREEN: { en: "Low", hi: "कम" }, YELLOW: { en: "Moderate", hi: "मध्यम" }, ORANGE: { en: "High", hi: "उच्च" },
  RED: { en: "Severe", hi: "गंभीर" }, UNAVAILABLE: { en: "Unavailable", hi: "उपलब्ध नहीं" },
};
export const label = (l: Level, lang: Lang = "en") => LABEL[l][lang];

// --- Windows -------------------------------------------------------------------------------------
export const WINDOW_NAME: Record<"live" | "sim", Record<WindowKey, Text>> = {
  live: { next_24h: { en: "Next 24 h", hi: "अगले 24 घंटे" }, day_2: { en: "24–48 h", hi: "24–48 घंटे" } },
  // The replay's two windows by date: 08:30 IST on SIM_DATE to 08:30 the next day, then the day after.
  sim: (() => {
    const d = new Date(`${SIM_DATE}T12:00:00Z`), day = (n: number) => new Date(d.getTime() + n * 86400_000).getUTCDate();
    const mon = d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" }), monHi = d.toLocaleString("hi-IN", { month: "long", timeZone: "UTC" });
    return {
      next_24h: { en: `${day(0)}–${day(1)} ${mon} (0–24 h)`, hi: `${day(0)}–${day(1)} ${monHi} (0–24 घंटे)` },
      day_2: { en: `${day(1)}–${day(2)} ${mon} (24–48 h)`, hi: `${day(1)}–${day(2)} ${monHi} (24–48 घंटे)` },
    };
  })(),
};
export const windowName = (k: WindowKey, sim: boolean, lang: Lang = "en") => WINDOW_NAME[sim ? "sim" : "live"][k][lang];

export const fmtIst = (iso: string, lang: Lang = "en") => new Date(iso).toLocaleString(lang === "hi" ? "hi-IN" : "en-IN", {
  timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false,
});
export const fmtTime = (iso: string, lang: Lang = "en") => new Date(iso).toLocaleString(lang === "hi" ? "hi-IN" : "en-IN", {
  timeZone: "Asia/Kolkata", weekday: "short", hour: "numeric", minute: "2-digit", hour12: true,
});

/** Expected rain in words: a single figure for recorded rain, the models' range for a forecast. */
export function rainText(r: Rain | null, lang: Lang = "en"): string | null {
  if (!r || r.max_mm === null) return null;
  const mm = lang === "hi" ? "मिमी" : "mm";
  const lo = r.min_mm ?? r.max_mm;
  const amount = lo === r.max_mm || Math.abs(r.max_mm - lo) < 0.5 ? `${Math.round(r.max_mm)} ${mm}` : `${Math.round(lo)}–${Math.round(r.max_mm)} ${mm}`;
  if (r.basis === "recorded") return lang === "hi" ? `${amount} (दर्ज, 24 घंटे में)` : `${amount} in 24 h (recorded)`;
  return lang === "hi" ? `${amount} (24 घंटे में, मौसम मॉडलों का पूर्वानुमान)` : `${amount} in 24 h (forecast range across weather models)`;
}

// --- Loading ------------------------------------------------------------------------------------
/** Older than this, a live forecast is shown as unavailable (grey), never as low risk. */
export const FRESH_MAX_H = 14;

async function detail(res: Response): Promise<string> {
  const d = await res.json().catch(() => ({}));
  return typeof d.detail === "string" ? d.detail : `Request failed (${res.status})`;
}
const cache = new Map<string, Promise<EngineView>>();
function once(key: string, f: () => Promise<EngineView>): Promise<EngineView> {
  if (!cache.has(key)) {
    const p = f();
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return cache.get(key)!;
}
/** Simulator: the replay of SIM_DATE. Past results never change, so the stored copy (no server wake-up) when it is the right day. */
export const fetchReplay = (date: string) => once(`at:${date}`, async () => {
  try {
    const d = await fetchStored<EngineView>("engine_sim");
    if (d.date === date && d.mode === "replay") return d;
  } catch { /* not stored: ask the server */ }
  const res = await fetch(`${API_URL}/engine/at?date=${date}`);
  if (!res.ok) throw new Error(await detail(res));
  return res.json();
});
/** Live: the engine on forecast rain. The server recomputes once an hour; asked again every 10 minutes. */
export const fetchLive = () => once(`live:${Math.floor(Date.now() / 600_000)}`, async () => {
  const res = await fetch(`${API_URL}/engine/live`);
  if (!res.ok) throw new Error(await detail(res));
  return res.json();
});

/** Hours since a live forecast was issued (null for a replay). */
export const ageHours = (v: EngineView, now = Date.now()) =>
  v.mode === "forecast" && v.issued_at ? (now - new Date(v.issued_at).getTime()) / 3.6e6 : null;

/** A view that can no longer be trusted (too old) becomes all grey, with the reason, instead of keeping its colours. */
export function guard(v: EngineView, now = Date.now()): EngineView {
  const age = ageHours(v, now);
  if (age === null || age <= FRESH_MAX_H || !v.available) return v;
  const why = { code: "stale", en: "The last forecast is too old to use, so there is no risk assessment right now.",
    hi: "आख़िरी पूर्वानुमान बहुत पुराना है, इसलिए अभी जोखिम का आकलन नहीं है।" };
  const grey = (w: Window): Window => {
    const rows = w.hotspots.map((r) => ({ ...r, level: "UNAVAILABLE" as Level, onset_at: null, peak_at: null, reasons: [why],
      details: { ...r.details, unavailable: "stale" } }));
    return { ...w, hotspots: rows, counts: { GREEN: 0, YELLOW: 0, ORANGE: 0, RED: 0, UNAVAILABLE: rows.length } };
  };
  return { ...v, available: false, stale: true, unavailable_reason: why.en,
    windows: { next_24h: grey(v.windows.next_24h), day_2: grey(v.windows.day_2) } };
}

export type EngineState = { view: EngineView | null; error: string | null; sim: boolean };
/** The engine's view for the mode the site is in (live, or the simulator's replay), kept fresh. */
export function useEngine(): EngineState {
  const sim = useSim();
  const [state, setState] = useState<EngineState>({ view: null, error: null, sim });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (sim) return;
    const t = setInterval(() => setTick((n) => n + 1), 10 * 60_000);
    return () => clearInterval(t);
  }, [sim]);
  useEffect(() => {
    let alive = true;
    setState((s) => (s.sim === sim ? s : { view: null, error: null, sim }));
    (sim ? fetchReplay(SIM_DATE) : fetchLive())
      .then((v) => { if (alive) setState({ view: v, error: null, sim }); })
      .catch((e) => { if (alive) setState((s) => ({ view: sim ? null : s.view, error: e instanceof Error ? e.message : String(e), sim })); });
    return () => { alive = false; };
  }, [sim, tick]);
  return { ...state, view: state.view && state.sim === sim ? guard(state.view) : null };
}

/** Map point id (MCG-001 ...) -> the engine's row for it in a window. */
export function byMcgId(rows: Row[]): Map<string, Row> {
  const m = new Map<string, Row>();
  for (const r of rows) for (const id of r.mcg_ids) m.set(id, r);
  return m;
}
/** The rows of a window, most serious first (the server already orders them; kept for safety). */
export const serious = (rows: Row[]) =>
  [...rows].sort((a, b) => RANK[b.level] - RANK[a.level] || (b.details.risk ?? -1) - (a.details.risk ?? -1));
/** Rows at Moderate or worse. */
export const atRisk = (rows: Row[]) => rows.filter((r) => RANK[r.level] >= RANK.YELLOW);

/** How many map points are at each level in a window (a point without an engine row is grey). */
export function countPoints(ids: string[], rows: Row[] | null): Record<Level, number> {
  const by = rows ? byMcgId(rows) : null;
  const c: Record<Level, number> = { RED: 0, ORANGE: 0, YELLOW: 0, GREEN: 0, UNAVAILABLE: 0 };
  for (const id of ids) c[by?.get(id)?.level ?? "UNAVAILABLE"] += 1;
  return c;
}
