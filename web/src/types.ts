// Shapes of the Agrim API's answers. Flood risk itself (levels, rows, windows) is typed in
// engine.ts, next to the MCG flood-risk engine that is its only source.
import type { Level, WindowKey } from "./engine";

export type View = "home" | "forecast" | "ops" | "field" | "field-collection" | "about" | "login" | "community" | "spot";
export type AboutTab = "about" | "method" | "data" | "sensors" | "sources";

// --- MCG operations desk (api/orders.py, api/ops.py) ---

export type OrderItem = {
  hotspot_id: string; name: string; zone: string; ward: number | null; level: Exclude<Level, "GREEN" | "UNAVAILABLE">;
  onset: string; t12: string; t3: string; t24: string; peak_at: string | null; action: string | null;
};

export type Orders = {
  zone: string;
  window: WindowKey;
  exercise: boolean;
  issued_at: string;
  counts: Record<Level, number>;
  text: string;
  items: OrderItem[];
  sms: { hotspot_id: string; level: Level; text: string }[];
  zones: string[];
};


// --- Citizen alerts (api/alerts.py) ---

export type AlertDraft = {
  hotspot_id: string; name: string; level: Level; sms_en: string; sms_hi: string; ivr: string;
  all_clear_en?: string; all_clear_hi?: string;   // sent by an officer after the rain, once the spot is checked
};

