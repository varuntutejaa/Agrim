// Thin wrappers around the Agrim API.
import { tracked } from "./server";
import type {
  CheckItem, CheckTick, DrainageLayers, FeedbackRecord, HotspotCollection, Orders, OverrideRecord, RainCollection,
  AlertDraft, AlertRecord, Backtest, CitizenItem, CriticalNodes, ModelStatus, ProposedSensors, PublicOverride, NearUnderpass, ReplayEvent, Requester, RiskLevel, RiskResult, Scorecard, SimRequest,
  SimResult,
} from "./types";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function getJson<T>(path: string): Promise<T> {
  const res = await tracked(fetch(`${API_URL}${path}`));
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`);
  return res.json() as Promise<T>;
}

// --- Stored copy -------------------------------------------------------------
// web/public/snapshot holds a copy of the public API answers, taken before each
// deploy by scripts/web_snapshot.py. It is shown only while the live server is
// slow to answer (asleep) or unreachable, always labelled with its age, and
// replaced as soon as live data arrives.

const STORED_AFTER_MS = 1500;   // a warm server answers well within this

export async function fetchStored<T>(name: string): Promise<T> {
  const res = await fetch(`${import.meta.env.BASE_URL}snapshot/${name}.json`);
  if (!res.ok) throw new Error(`stored ${name} missing`);
  return res.json() as Promise<T>;
}

/** Live data; if it is slow or fails, the stored copy meanwhile. `on` gets (data, isStored). */
export function liveOrStored<T>(live: () => Promise<T>, name: string, on: (data: T, stored: boolean) => void): Promise<void> {
  let liveArrived = false;
  let storedAsked = false;
  const useStored = () => {
    if (storedAsked) return;
    storedAsked = true;
    fetchStored<T>(name).then((d) => { if (!liveArrived) on(d, true); }).catch(() => {});
  };
  const timer = setTimeout(useStored, STORED_AFTER_MS);
  return live().then(
    (d) => { liveArrived = true; clearTimeout(timer); on(d, false); },
    (e) => { clearTimeout(timer); useStored(); throw e; },
  );
}

export const fetchHotspots = () => getJson<HotspotCollection>("/hotspots");
export const fetchRain = () => getJson<RainCollection>("/rain/latest");
export const fetchRisk = () => getJson<RiskResult>("/forecast/latest");

// The drainage layers are ~0.6 MB, so they are fetched only when the drainage view is opened.
export async function fetchDrainage(): Promise<DrainageLayers> {
  const [network, catchments, streams, drains] = await Promise.all([
    getJson<DrainageLayers["network"]>("/network"),
    getJson<GeoJSON.FeatureCollection>("/network/catchments"),
    getJson<GeoJSON.FeatureCollection>("/network/streams"),
    getJson<GeoJSON.FeatureCollection>("/network/drains"),
  ]);
  return { network, catchments, streams, drains };
}

// --- Simulator ---

export const fetchReplayEvents = () =>
  getJson<{ version: string; events: ReplayEvent[] }>("/simulate/events");
export const fetchReplayDates = () => getJson<{ dates: string[] }>("/simulate/dates");

export async function simulate(req: SimRequest, signal?: AbortSignal): Promise<SimResult> {
  const res = await tracked(fetch(`${API_URL}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  }));
  if (!res.ok) throw new Error(`simulate failed: ${res.status}`);
  return res.json() as Promise<SimResult>;
}

// --- MCG operations desk ---

/** Desk code (only needed when the server sets OPS_TOKEN). Kept in this browser only. */
const DESK_KEY = "agrim.deskCode";
export const deskCode = {
  get: () => { try { return localStorage.getItem(DESK_KEY) ?? ""; } catch { return ""; } },
  set: (v: string) => { try { localStorage.setItem(DESK_KEY, v); } catch { /* private mode */ } },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function send<T>(path: string, body: unknown): Promise<T> {
  const res = await tracked(fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(deskCode.get() ? { "x-agrim-desk": deskCode.get() } : {}) },
    body: JSON.stringify(body),
  }));
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    const msg = typeof detail.detail === "string" ? detail.detail : `Request failed (${res.status})`;
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const fetchOrders = (zone: string, window: string) =>
  getJson<Orders>(`/orders/${encodeURIComponent(zone)}?window=${window}`);
export const fetchExerciseOrders = (req: SimRequest, zone: string) => send<Orders>("/orders/exercise", { ...req, zone });

export const fetchOverrides = () => getJson<{ available: boolean; overrides: OverrideRecord[] }>("/overrides");
export const fetchFeedback = () => getJson<{ available: boolean; feedback: FeedbackRecord[] }>("/feedback");
export const fetchChecklist = (runKey: string) =>
  getJson<{ available: boolean; ticks: CheckTick[] }>(`/checklist?run_key=${encodeURIComponent(runKey)}`);

export const postOverride = (body: {
  officer: string; hotspot_id: string; new_level: RiskLevel; reason: string; valid_hours: number;
  is_exercise: boolean; model_level: RiskLevel | null; run_id: string | null; requested_by: Requester;
}) => send<OverrideRecord>("/override", body);
export const approveOverride = (id: number, officer: string) => send<OverrideRecord>(`/override/${id}/approve`, { officer });
export const revokeOverride = (id: number, officer: string) => send<OverrideRecord>(`/override/${id}/revoke`, { officer });
export const postFeedback = (body: {
  officer: string; hotspot_id: string; event_date: string; flooded: boolean;
  depth: string | null; duration_hours: number | null; notes: string | null;
}) => send<FeedbackRecord>("/feedback", body);
export const postCheck = (body: { run_key: string; zone: string; hotspot_id: string; item: CheckItem; done: boolean; officer: string }) =>
  send<CheckTick>("/checklist", body);
export const resetExercise = () => send<{ ok: boolean }>("/exercise/reset", {});

export const fetchModelStatus = () => getJson<ModelStatus>("/model/status");

// --- Alerts and scorecard ---

type AlertSource = { source: "live" | "exercise"; window: string; sim?: SimRequest };

export const fetchPublicAlerts = (window: string) =>
  getJson<{ items: CitizenItem[]; underpasses?: NearUnderpass[] }>(`/alerts/public?window=${window}`);
export const fetchAlertDrafts = (req: AlertSource) =>
  send<{ exercise: boolean; channel: string; alerts: AlertDraft[] }>("/alerts/draft", req);
export const sendAlerts = (req: AlertSource & { officer: string; hotspot_ids: string[] }) =>
  send<{ sent: number; results: { channel: string; to: string; status: string; hotspot_id: string }[] }>("/alerts/send", req);
export const fetchAlertLog = () => getJson<{ available: boolean; alerts: AlertRecord[] }>("/alerts/log");
export const fetchScorecard = () => getJson<Scorecard>("/scorecard");

// --- Review items ---
export const fetchCritical = () => getJson<CriticalNodes>("/network/critical");
export const fetchBacktest = () => getJson<Backtest>("/backtest");
export const fetchPublicOverrides = () => getJson<{ available: boolean; overrides: PublicOverride[] }>("/overrides/public");
export const fetchProposedSensors = () => getJson<ProposedSensors>("/sensors/proposed");
