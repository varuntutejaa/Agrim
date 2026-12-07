import { API_URL } from "../api";
import type { EngineView, Level, Row, WindowKey } from "../engine";
import { SIM_DATE } from "../sim";
import type { McgPoint } from "./api";

export type Reading = string | number | boolean | null | undefined;
export type HourRow = Record<string, Reading>;

export type SpotEvidence = {
  point: McgPoint;
  hotspot_id: number | null;
  assessment: Row | null;
  vulnerability: {
    coordinates: [number | null, number | null];
    inputs: Record<string, number | null>;
    metadata: Record<string, Reading>;
    score: number | null;
    status: string;
    cause_text: string | null;
    causes: { key: string; points: number; present: number | null }[];
    components: { key: string; description: string; importance: number; reliability: number; weight: number;
      applied_weight: number | null; value: number | null; points: number | null }[];
  } | null;
  cell: { id: string; rain_center: [number, number]; rain_cell?: string; soil_center?: [number, number]; soil_cell?: string } | null;
  window: { key: WindowKey; start: string; end: string };
  mode: "replay" | "forecast";
  issued_at: string | null;
  fetched_at: string | null;
  available: boolean;
  unavailable_reason: string | null;
  source: string | null;
  engine_model: string;
  calibration: EngineView["calibration"];
  calibrated_models: string[];
  models: Record<string, string>;
  caveats: string[];
  model: {
    features: string[]; log1p: string[]; training_years: number[];
    thresholds: Record<string, number>; weights: Record<string, number>; wetness_floor: number;
    bands: [number, number, string][]; tier_thresholds: number[]; warning_matrix: Record<string, Record<string, Level>>;
    vulnerability_floor: number;
  };
  series: Record<string, { hourly: HourRow[]; source_hours: HourRow[] }>;
};

export async function fetchSpotEvidence(pointId: string, window: WindowKey, replay: boolean, signal: AbortSignal) {
  const params = new URLSearchParams({ window });
  if (replay) params.set("date", SIM_DATE);
  const response = await fetch(`${API_URL}/engine/point-details/${encodeURIComponent(pointId)}?${params}`, { signal });
  if (!response.ok) throw new Error(String(response.status));
  return response.json() as Promise<SpotEvidence>;
}
