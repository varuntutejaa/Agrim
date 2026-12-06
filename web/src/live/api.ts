// Live-map data: MCG's waterlogging points (static file), resident reports and route checks (Agrim API).
import { API_URL, fetchStored } from "../api";
import { authHeaders, sessionEnded } from "../auth";
import { simDate, simNow, simOn } from "../sim";
import type { Trip } from "./store";

export type McgPoint = {
  id: string; name: string; lat: number; lon: number; ward: string | null; zone: string | null; landmark: string;
  cause: string; source_gps: string; gps_status: "as printed" | "corrected" | "approximate"; gps_note: string; note: string;
};
export type McgFile = { meta: { source: string; points: number; serials_in_list: number; serials_absent_from_list: number[];
  skipped: { id: string; name: string; why: string }[] }; points: McgPoint[] };

export type Post = {
  id: string; created_at: string; lat: number; lon: number; accuracy_m: number | null;
  location_source: "gps" | "search" | "map" | "photo"; place_name: string | null;
  kind: "waterlogging" | "drain_blocked" | "road_blocked" | "other"; depth: "ankle" | "knee" | "waist" | "vehicles_stuck" | null;
  note: string; display_name: string; status: "visible" | "hidden"; photo_url: string; verified: false;
  contact_name?: string; contact_phone?: string | null;
};

async function detail(res: Response): Promise<string> {
  const d = await res.json().catch(() => ({}));
  if (typeof d.detail === "string") return d.detail;
  if (Array.isArray(d.detail)) return d.detail.map((x: { msg?: string }) => (x.msg ?? "").replace(/^Value error, /, "")).filter(Boolean).join("; ");
  return `Request failed (${res.status})`;
}

// --- The MCG flood-risk engine (flood_ml_engine/, GET /engine/...) ---------------------------------
// Rain x each MCG hotspot's static vulnerability. Relative severity, not a probability. Simulator: a replay on
// the IMERG satellite rain recorded then; live: the engine's ERA5 model on forecast rain (ECMWF, GFS, ICON).
export type EngineLevel = "GREEN" | "YELLOW" | "ORANGE" | "RED" | "UNAVAILABLE";
export type EngineRow = {
  hotspot_id: number; name: string; mcg_ids: string[]; level: EngineLevel; level_upper: EngineLevel;
  hazard: number | null; hazard_band: string; V: number | null; risk: number | null; risk_lo: number | null; risk_hi: number | null;
  peak_at: string; flags: string[];
};
export type EngineWindow = { start: string; end: string; counts: Record<EngineLevel, number>; provisional: boolean; hotspots: EngineRow[] };
export type EngineAt = {
  date: string; source: string; windows: Record<"next_24h" | "day_2", EngineWindow>;
  not_assessable: { hotspot_id: number; name: string; mcg_ids: string[]; reason: string }[];
  method: string; actions: Record<string, string>; vuln_floor: number; disclaimer: string;
};
export type EngineStatic = {
  hotspots: { hotspot_id: number; name: string; mcg_ids: string[]; ward: number | null; zone: number | null; V: number | null;
    tier: string | null; rank: number | null; status: string; cluster: string | null; top_driver: string | null; cause: string | null }[];
  scored: number; disclaimer: string;
};
/** Live mode: the engine's ERA5 model on forecast rain from three weather models (GET /engine/live). */
export type EngineModelRun = { level: EngineLevel; risk?: number; hazard?: number; peak_at?: string; hours?: number };
export type EngineLiveRow = {
  hotspot_id: number; name: string; mcg_ids: string[]; level: EngineLevel; level_max: EngineLevel; V: number | null;
  models: Record<string, EngineModelRun>; flags: string[];
};
export type EngineLive = {
  issued_at: string; kind: "forecast"; stale: boolean; source: string; models: Record<string, string>; engine_model: string;
  calibration: { fit_years: number[]; built_at: string } | null;
  windows: Record<"next_24h" | "day_2", { start: string; end: string; counts: Record<EngineLevel, number>; hotspots: EngineLiveRow[] }>;
  not_assessable: { hotspot_id: number; name: string; mcg_ids: string[]; reason: string }[];
  actions: Record<string, string>; vuln_floor: number; caveats: string[]; disclaimer: string;
};
export type EngineAny = EngineAt | EngineLive;
export const isLiveEngine = (e: EngineAny | null): e is EngineLive => !!e && "issued_at" in e;
export const ENGINE_COLOR: Record<EngineLevel, string> = { RED: "#b91c1c", ORANGE: "#f97316", YELLOW: "#facc15", GREEN: "#16a34a", UNAVAILABLE: "#9ca3af" };
export const ENGINE_ORDER: EngineLevel[] = ["GREEN", "YELLOW", "ORANGE", "RED", "UNAVAILABLE"];

async function storedThenLive<T>(name: string, path: string, ok: (d: T) => boolean = () => true): Promise<T> {
  // Past results never change: the stored copy (no server wake-up) when it is the right one, else live.
  try {
    const d = await fetchStored<T>(name);
    if (ok(d)) return d;
  } catch { /* not stored: ask the server */ }
  const res = await fetch(`${API_URL}${path}`);
  if (!res.ok) throw new Error(await detail(res));
  return res.json();
}
const engineCache = new Map<string, Promise<unknown>>();
function once<T>(key: string, f: () => Promise<T>): Promise<T> {
  if (!engineCache.has(key)) {
    const p = f();
    p.catch(() => engineCache.delete(key));
    engineCache.set(key, p);
  }
  return engineCache.get(key) as Promise<T>;
}
/** Simulator mode: the engine's peak warning per hotspot for the site's two windows on `date`. */
export const fetchEngineAt = (date: string) =>
  once(`at:${date}`, () => storedThenLive<EngineAt>("engine_sim", `/engine/at?date=${date}`, (d) => d.date === date));
/** Live mode: the engine on forecast rain. The server recomputes it once an hour; asked again after 10 minutes. */
export const fetchEngineLive = () =>
  once(`live:${Math.floor(Date.now() / 600_000)}`, async () => {
    const res = await fetch(`${API_URL}/engine/live`);
    if (!res.ok) throw new Error(await detail(res));
    return (await res.json()) as EngineLive;
  });
/** Each hotspot's static vulnerability (both modes). */
export const fetchEngineHotspots = () => once("static", () => storedThenLive<EngineStatic>("engine_hotspots", "/engine/hotspots"));
/** Map point id -> the engine's row for it. */
export function byMcgId<T extends { mcg_ids: string[] }>(rows: T[]): Map<string, T> {
  const m = new Map<string, T>();
  for (const r of rows) for (const id of r.mcg_ids) m.set(id, r);
  return m;
}

export async function fetchMcgPoints(): Promise<McgFile> {
  const res = await fetch(`${import.meta.env.BASE_URL}layers/mcg_points.json`);
  if (!res.ok) throw new Error("MCG points unavailable");
  return res.json();
}

export async function fetchPosts(hours = 168): Promise<Post[]> {
  const res = await fetch(`${API_URL}/community/posts?hours=${simOn() ? 24 * 30 : hours}&limit=100`);
  if (!res.ok) throw new Error(await detail(res));
  const posts: Post[] = (await res.json()).posts;
  if (!simOn()) return posts;
  // Simulator: only reports from the `hours` before "now" on the simulator's day.
  const until = simNow().getTime(), since = until - hours * 3600_000;
  return posts.filter((p) => { const t = new Date(p.created_at).getTime(); return t >= since && t <= until; });
}

export async function fetchStaffPosts(): Promise<Post[]> {
  const res = await fetch(`${API_URL}/community/posts/staff?hours=168`, { headers: authHeaders() });
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new Error(await detail(res));
  return (await res.json()).posts;
}

export async function moderatePost(id: string, action: "hide" | "unhide"): Promise<void> {
  const res = await fetch(`${API_URL}/community/posts/${id}/${action}`, { method: "POST", headers: authHeaders() });
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new Error(await detail(res));
}

export type NewPost = {
  client_id: string; contact_name: string; contact_phone: string | null; show_name: boolean; consent: boolean;
  lat: number; lon: number; accuracy_m: number | null; location_source: Post["location_source"]; place_name: string | null;
  kind: Post["kind"]; depth: Post["depth"]; note: string; photo_b64: string;
};

export async function sendPost(body: NewPost): Promise<Post> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/community/posts`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("No connection. Check your internet and try again.");
  }
  if (!res.ok) throw new Error(await detail(res));
  return (await res.json()).post;
}

export async function checkRoute(q: { from?: string; to?: string; from_lat?: number; from_lon?: number; to_lat?: number; to_lon?: number }): Promise<Trip> {
  const params = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)]));
  const d = simDate();
  if (d) params.set("sim_date", d);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/routes/check?${params}`);
  } catch {
    throw new Error("No connection to the route service. Try again.");
  }
  if (!res.ok) throw new Error(await detail(res));
  return res.json();
}

export const photoSrc = (path: string) => `${API_URL}${path}`;
