// Live-map data: MCG's waterlogging points (static file), resident reports and route checks (Agrim API).
// Flood risk on the points comes from the MCG risk engine (../engine.ts).
import { API_URL } from "../api";
import type { WindowKey } from "../engine";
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
  note: string; display_name: string; status: "visible" | "hidden"; photo_url: string;
  verified: boolean; verified_at?: string | null;           // checked and marked verified by MCG staff on the desk
  source?: "mcg" | "resident"; posted_by?: string | null;   // "mcg": posted by signed-in MCG staff (verified at once)
  contact_name?: string; contact_phone?: string | null;
  review?: "verified" | "left" | null; reviewed_by?: string | null; reviewed_at?: string | null;   // staff feed only
};

async function detail(res: Response): Promise<string> {
  const d = await res.json().catch(() => ({}));
  if (typeof d.detail === "string") return d.detail;
  if (Array.isArray(d.detail)) return d.detail.map((x: { msg?: string }) => (x.msg ?? "").replace(/^Value error, /, "")).filter(Boolean).join("; ");
  return `Request failed (${res.status})`;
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

/** The public feed for the last `hours`, without the simulator's date filter (the MCG desk's demo view). */
export async function fetchRecentPosts(hours = 168): Promise<Post[]> {
  const res = await fetch(`${API_URL}/community/posts?hours=${hours}&limit=100`);
  if (!res.ok) throw new Error(await detail(res));
  const posts: Post[] = (await res.json()).posts;
  return posts.map((p) => ({ ...p, review: p.verified ? "verified" : null, reviewed_at: p.verified_at ?? null }));
}

export async function fetchStaffPosts(): Promise<Post[]> {
  const res = await fetch(`${API_URL}/community/posts/staff?hours=168`, { headers: authHeaders() });
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new Error(await detail(res));
  return (await res.json()).posts;
}

export async function moderatePost(id: string, action: "hide" | "unhide" | "verify" | "leave" | "reopen"): Promise<void> {
  const res = await fetch(`${API_URL}/community/posts/${id}/${action}`, { method: "POST", headers: authHeaders() });
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new Error(await detail(res));
}

export type NewPost = {
  client_id: string; contact_name: string; contact_phone: string | null; show_name: boolean; consent: boolean;
  lat: number; lon: number; accuracy_m: number | null; location_source: Post["location_source"]; place_name: string | null;
  kind: Post["kind"]; depth: Post["depth"]; note: string; photo_b64: string;
};

/** The preset name and phone that a staff member's report is filed under (it posts as MCG). */
export async function fetchMcgContact(): Promise<{ name: string; phone: string | null }> {
  const res = await fetch(`${API_URL}/community/mcg-contact`, { headers: authHeaders() });
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new Error(await detail(res));
  return res.json();
}

/** Sends a report. Signed-in staff send their session, so the server files it as MCG's (verified). */
export async function sendPost(body: NewPost): Promise<Post> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/community/posts`, { method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() }, body: JSON.stringify(body) });
  } catch {
    throw new Error("No connection. Check your internet and try again.");
  }
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new Error(await detail(res));
  return (await res.json()).post;
}

export async function checkRoute(q: { from?: string; to?: string; from_lat?: number; from_lon?: number; to_lat?: number; to_lon?: number;
  window?: WindowKey }, signal?: AbortSignal): Promise<Trip> {
  const params = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)]));
  const d = simDate();
  if (d) params.set("sim_date", d);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/routes/check?${params}`, { signal });
  } catch {
    if (signal?.aborted) throw signal.reason;
    throw new Error("No connection to the route service. Try again.");
  }
  if (!res.ok) throw new Error(await detail(res));
  return res.json();
}

export const photoSrc = (path: string) => `${API_URL}${path}`;
