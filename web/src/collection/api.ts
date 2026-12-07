import { API_URL } from "../api";
import { authHeaders, sessionEnded } from "../auth";

type Value = string | number | null;
export type Hotspot = {
  hotspot_id: number;
  name: string;
  ward: number | null;
  zone: number | null;
  lat: number | null;
  lon: number | null;
  coordinate_status: string | null;
  static: Record<string, Value>;
  terrain_source: string | null;
  cause_source: string;
  model_source: string;
};
export type Status = "flooded" | "not_flooded" | "not_inspected";
export type Observation = {
  hotspot_id: number; status: Status; observed_at: string; physically_inspected: boolean;
  depth_cm: number | null; flooded_area_m2: number | null; waterlogging_start: string | null; waterlogging_end: string | null;
  road_access: string | null; drainage_condition: string | null; pumps_deployed: number | null;
  pumping_start: string | null; pumping_end: string | null; remarks: string | null;
  id: string; photo_id: string | null; version: number; officer: string; submitted_at: string;
};
export type Weather = {
  source: string; cell: string | null; valid_at: string; fetched_at: string | null; status: string;
  rain: Record<string, number | null>; soil_moisture: number | null; peak_30min_rate_mm_h: number | null; quality: string[];
};
export type Evidence = {
  hotspot: Hotspot; valid_at: string; weather: Record<"imerg" | "era5" | "era5_atmosphere", Weather>;
  gauge: { source: string; mm: number | null; start: string; end: string; quality?: string } | null;
  retrospective_score: Record<string, Value> | null;
  advance_forecast: {
    source: string; issued_at: string; upstream_issued_at: string | null; valid_at: string;
    previous_warning?: Value; models: Record<string, Record<string, Value>>;
  } | null;
};
export type Register = {
  day: string;
  summary: Record<"total" | "inspected" | "flooded" | "verified_non_flooded" | "pending", number>;
  rows: {
    hotspot_id: number; rainfall: { mm: number; source: string; valid_at: string } | null;
    inspected: boolean; reports: Observation[]; last_inspection_at: string | null;
  }[];
};
export type Metrics = {
  verified: number; positive: number; negative: number; events: number; hotspots: number; hotspots_total: number;
  static_complete: number; weather_complete: number; advance_complete: number; readiness: string;
};
export type Revision = { version: number; actor: string; saved_at: string; snapshot: Observation };

async function request(path: string, options: RequestInit = {}) {
  const response = await fetch(`${API_URL}/field-collection${path}`, {
    ...options, cache: "no-store", headers: { ...authHeaders(), ...options.headers },
  });
  if (response.ok) return response;
  if (response.status === 401) sessionEnded();
  const body = await response.json().catch(() => ({}));
  const d = body.detail;
  const message = typeof d === "string" ? d : Array.isArray(d) ? d.map((e) => e.msg).join("\n")
    : d?.message ? [d.message, ...(d.errors ?? [])].join("\n") : `Request failed (${response.status}).`;
  throw new Error(message);
}

export async function load<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await request(path, { signal })).json();
}

export async function saveObservation(body: Record<string, unknown>, edit?: Observation): Promise<Observation> {
  return (await request(edit ? `/observations/${edit.id}?version=${edit.version}` : "/observations", {
    method: edit ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  })).json();
}

export async function uploadSheet(file: File, format: string): Promise<{ imported: number }> {
  return (await request(`/sheet?format=${format}`, { method: "POST", body: file })).json();
}

export async function download(path: string, filename: string) {
  const response = await request(path);
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function photoUrl(id: string, signal: AbortSignal) {
  return URL.createObjectURL(await (await request(`/photos/${id}`, { signal })).blob());
}

export function istInput(value: string) {
  const date = new Date(value);
  return new Date(date.getTime() + 330 * 60_000).toISOString().slice(0, 16);
}
export const istValue = (value: string) => value ? `${value.length === 16 ? value + ":00" : value}+05:30` : null;
export const istDisplay = (value: string | null) => value ? new Date(value).toLocaleString("en-IN", {
  timeZone: "Asia/Kolkata", year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false,
}) : "—";
export const statusName: Record<Status, string> = { flooded: "Flooded", not_flooded: "Not flooded", not_inspected: "Not inspected" };
