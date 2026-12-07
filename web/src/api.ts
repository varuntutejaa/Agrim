// Thin wrappers around the Agrim API. Flood risk comes only from the MCG risk engine (engine.ts).
import { authHeaders, sessionEnded } from "./auth";
import { tracked } from "./server";
import type { WindowKey } from "./engine";
import type { AlertDraft, AlertRecord, CheckItem, CheckTick, Orders } from "./types";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function getJson<T>(path: string): Promise<T> {
  const res = await tracked(fetch(`${API_URL}${path}`, { headers: authHeaders() }));
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new ApiError(res.status, `${path} failed: ${res.status}`);
  return res.json() as Promise<T>;
}

// --- Stored copy -------------------------------------------------------------
// web/public/snapshot holds copies of API answers that never go out of date, taken before
// each deploy by scripts/web_snapshot.py: the simulator's storm replay and its IMD rain.
// The live forecast is never stored: when it can't be loaded the map shows
// "Information unavailable" (grey), not an old copy.

export async function fetchStored<T>(name: string): Promise<T> {
  const res = await fetch(`${import.meta.env.BASE_URL}snapshot/${name}.json`);
  if (!res.ok) throw new Error(`stored ${name} missing`);
  return res.json() as Promise<T>;
}

/** IMD rain-gauge rain around Gurugram: per 0.25° cell, for the 24 h windows from 08:30 IST
 *  on date - 1, date, date + 1 and date + 2 (GET /rain/imd). */
export type ImdGrid = {
  date: string; source: string; day: string; cells: [number, number][]; cell_deg: number; provisional: boolean;
  windows: { from: string; to: string; imd_day: string; mm: (number | null)[] }[];
};
let imdCache: { date: string; p: Promise<ImdGrid> } | null = null;
/** Past data that never changes: the stored copy if it is for that day (fast, no server), else live. */
export function fetchImdRain(date: string): Promise<ImdGrid> {
  if (imdCache?.date !== date) {
    const p = fetchStored<ImdGrid>("imd_sim").then((g) => { if (g.date !== date) throw new Error("other day"); return g; })
      .catch(() => getJson<ImdGrid>(`/rain/imd?date=${date}`));
    p.catch(() => { if (imdCache?.p === p) imdCache = null; });
    imdCache = { date, p };
  }
  return imdCache.p;
}
/** The grid cell containing a point (nearest cell centre). */
export const imdCellOf = (g: ImdGrid, lat: number, lon: number) =>
  g.cells.reduce((best, c, i) => ((c[0] - lat) ** 2 + (c[1] - lon) ** 2 < (g.cells[best][0] - lat) ** 2 + (g.cells[best][1] - lon) ** 2 ? i : best), 0);
/** IMD's rainfall category for a 24 h total. */
export function imdCategory(mm: number | null): { en: string; hi: string } {
  if (mm === null) return { en: "No data", hi: "डेटा नहीं" };
  if (mm <= 0) return { en: "No rain", hi: "बारिश नहीं" };
  if (mm < 2.5) return { en: "Very light rain", hi: "बहुत हल्की बारिश" };
  if (mm < 15.6) return { en: "Light rain", hi: "हल्की बारिश" };
  if (mm < 64.5) return { en: "Moderate rain", hi: "मध्यम बारिश" };
  if (mm < 115.6) return { en: "Heavy rain", hi: "भारी बारिश" };
  if (mm < 204.5) return { en: "Very heavy rain", hi: "बहुत भारी बारिश" };
  return { en: "Extremely heavy rain", hi: "अत्यंत भारी बारिश" };
}

// --- MCG operations desk ---

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function send<T>(path: string, body: unknown): Promise<T> {
  const res = await tracked(fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  }));
  if (res.status === 401) sessionEnded();
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    const msg = typeof detail.detail === "string" ? detail.detail : `Request failed (${res.status})`;
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

/** Orders from the engine's levels: the live forecast, or with simDate a drill on the simulator's replay. */
export const fetchOrders = (zone: string, window: WindowKey, simDate: string | null) =>
  getJson<Orders>(`/orders/${encodeURIComponent(zone)}?window=${window}${simDate ? `&sim_date=${simDate}` : ""}`);
export const fetchChecklist = (runKey: string) =>
  getJson<{ available: boolean; ticks: CheckTick[] }>(`/checklist?run_key=${encodeURIComponent(runKey)}`);
export const postCheck = (body: { run_key: string; zone: string; hotspot_id: string; item: CheckItem; done: boolean; officer: string }) =>
  send<CheckTick>("/checklist", body);
export const resetExercise = () => send<{ ok: boolean }>("/exercise/reset", {});

// --- Citizen alerts (Severe spots) ---

type AlertSource = { window: WindowKey; sim_date?: string | null };
export const fetchAlertDrafts = (req: AlertSource) =>
  send<{ exercise: boolean; channel: string; alerts: AlertDraft[] }>("/alerts/draft", req);
export const sendAlerts = (req: AlertSource & { officer: string; hotspot_ids: string[] }) =>
  send<{ sent: number; results: { channel: string; to: string; status: string; hotspot_id: string }[] }>("/alerts/send", req);
export const fetchAlertLog = () => getJson<{ available: boolean; alerts: AlertRecord[] }>("/alerts/log");
