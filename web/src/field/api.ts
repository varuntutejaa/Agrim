// Field Report API calls (api/field.py).
import { API_URL } from "../api";
import { authHeaders, sessionEnded } from "../auth";
import { tracked } from "../server";
import type { Payload, Spot } from "./logic";
import { SendError } from "./queue";

export type RainStatus = {
  rain_active: boolean; threshold_mm_per_h: number; window_h: number; max_mm_per_h: number | null;
  at_point?: string; at_time?: string; note?: string;
};
export type ModelRain = { last_1h_mm: number | null; last_3h_mm: number | null; label: string };
export type FieldSpot = Spot & { source: string; pin: string };
export type FieldContext = {
  nearest: (FieldSpot & { distance_m: number }) | null; rain: ModelRain; rain_status: RainStatus; near_m: number;
};
export type FieldReport = {
  id: string; created_at: string; observed_at: string; trigger: string; location_id: string | null;
  new_place_name: string | null; lat: number | null; lon: number | null; gps_accuracy_m: number | null;
  pin_lat: number | null; pin_lon: number | null;
  distance_to_spot_m: number | null; distance_reason: string | null; water: boolean; depth_class: string | null;
  depth_cm: number | null; duration_class: string | null; drains_blocked: string; passable: string; note: string | null;
  photo_url: string | null; photo_taken_at: string | null; model_rain_1h_mm: number | null; model_rain_3h_mm: number | null;
  alert_level: string | null; reporter_id: string; zone: string | null; is_demo: boolean; status: "pending" | "approved" | "rejected";
  reviewed_by: string | null; reviewed_at: string | null; review_note: string | null; forecast_vs_reality: string;
};

async function get<T>(path: string, staff = false): Promise<T> {
  const res = await tracked(fetch(`${API_URL}${path}`, { headers: staff ? authHeaders() : {} }));
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new SendError(res.status, await detail(res));
  return res.json() as Promise<T>;
}

async function detail(res: Response): Promise<string> {
  const d = await res.json().catch(() => ({}));
  if (typeof d.detail === "string") return d.detail;
  if (Array.isArray(d.detail)) return d.detail.map((x: { msg?: string }) => x.msg ?? "").filter(Boolean).join("; ");
  return `Request failed (${res.status})`;
}

export const fetchRainStatus = () => get<RainStatus>("/field/rain-status");
export const fetchFieldLocations = () => get<{ locations: FieldSpot[] }>("/field/locations");
export const fetchFieldContext = (lat: number, lon: number) =>
  get<FieldContext>(`/field/context?lat=${lat.toFixed(6)}&lon=${lon.toFixed(6)}`);

/** Send one report as the signed-in staff member. Throws SendError: status 0 = no connection,
 *  401 = signed out (both keep it queued until it can go). */
export async function sendFieldReport(p: Payload): Promise<{ warnings: string[]; created: boolean }> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/field-reports`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(p),
    });
  } catch (e) {
    throw new SendError(0, e instanceof Error ? e.message : "no connection");
  }
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new SendError(res.status, await detail(res));
  return res.json();
}

export const fetchFieldReports = (status: "pending" | "approved" | "rejected" | "all") =>
  get<{ reports: FieldReport[]; counts: Record<string, number> }>(`/field-reports${status === "all" ? "" : `?status=${status}`}`, true);

export async function reviewFieldReport(id: string, body: { decision: "approve" | "reject"; reviewer: string; note?: string; add_location?: boolean }) {
  const res = await tracked(fetch(`${API_URL}/field-reports/${id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  }));
  if (res.status === 401) sessionEnded();
  if (!res.ok) throw new SendError(res.status, await detail(res));
  return res.json() as Promise<{ report: FieldReport; added_location: string | null }>;
}

export const photoSrc = (path: string | null) => (path ? `${API_URL}${path}` : null);
