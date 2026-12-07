// Field Report form rules, kept free of React so they can be tested.
// The server checks the same things (api/field.py); this gives the crew the
// message before they press Send.

export type Depth = "ankle" | "knee" | "waist" | "vehicles_stuck";
export type Duration = "lt1h" | "1to3h" | "gt3h" | "unknown";
export type Trigger = "rain_banner" | "daily_check" | "manual";
export type PlaceMode = "suggested" | "choose" | "new";

export const NEAR_M = 300;
export const PHOTO_OLD_H = 2;
// Depth in cm by convention (same as the server).
export const DEPTH_CM: Record<Depth, number> = { ankle: 15, knee: 45, waist: 90, vehicles_stuck: 60 };

export type Spot = { location_id: string; name: string; lat: number; lon: number; alert_level?: string | null };
export type Gps = { lat: number; lon: number; accuracy: number };
export type Photo = { b64: string; takenAt: string | null; lat: number | null; lon: number | null; width: number; height: number };

export type FieldForm = {
  placeMode: PlaceMode;
  locationId: string | null;            // chosen or suggested spot
  newPlaceName: string;
  pin: { lat: number; lon: number } | null;   // the exact spot, pinned on the satellite map (new place: else GPS)
  photo: Photo | null;
  water: boolean | null;
  depth: Depth | null;
  duration: Duration | null;
  drains: "yes" | "no" | "cant_see" | null;
  passable: "yes" | "slow" | "no" | null;
  note: string;
  distanceReason: string;
};

export const emptyForm = (): FieldForm => ({
  placeMode: "suggested", locationId: null, newPlaceName: "", pin: null, photo: null, water: null, depth: null,
  duration: null, drains: null, passable: null, note: "", distanceReason: "",
});

/** Distance in metres between two points. */
export function haversineM(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const r = 6371000, toRad = Math.PI / 180;
  const dp = (bLat - aLat) * toRad, dl = (bLon - aLon) * toRad;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(aLat * toRad) * Math.cos(bLat * toRad) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

export function nearestSpot(spots: Spot[], lat: number, lon: number): { spot: Spot; distance: number } | null {
  let best: { spot: Spot; distance: number } | null = null;
  for (const s of spots) {
    const d = haversineM(lat, lon, s.lat, s.lon);
    if (!best || d < best.distance) best = { spot: s, distance: d };
  }
  return best;
}

/** Severe and High-risk spots first, then Moderate, then the rest by name: what a crew should check first in the rain. */
export function riskyFirst(spots: Spot[]): Spot[] {
  // The MCG risk engine's level at the spot: Severe, High, Moderate first; low risk and unassessed last.
  const order: Record<string, number> = { RED: 0, ORANGE: 1, YELLOW: 2, GREEN: 3 };
  const rank = (s: Spot) => order[s.alert_level ?? ""] ?? 4;
  return [...spots].sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
}

/** Distance from the GPS fix to the chosen known spot, or null. */
export function distanceToSpot(form: FieldForm, gps: Gps | null, spots: Spot[]): number | null {
  if (!gps || form.placeMode === "new" || !form.locationId) return null;
  const s = spots.find((x) => x.location_id === form.locationId);
  return s ? haversineM(gps.lat, gps.lon, s.lat, s.lon) : null;
}

export type Check = { errors: string[]; warnings: string[]; distance: number | null };

/** Errors block Send; warnings are shown but don't. Keys match fieldText().err. */
export function validate(form: FieldForm, ctx: { gps: Gps | null; spots: Spot[]; crewId: string; now: Date }): Check {
  const errors: string[] = [], warnings: string[] = [];
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$/.test(ctx.crewId.trim()) || /\d{7,}/.test(ctx.crewId)) errors.push("crew");
  if (form.placeMode === "new") {
    if (!form.newPlaceName.trim()) errors.push("place");
    if (!form.pin && !ctx.gps) errors.push("pin");
  } else if (!form.locationId) errors.push("place");
  if (form.water === null) errors.push("water");
  if (form.water) {
    if (!form.depth) errors.push("depth");
    if (!form.duration) errors.push("duration");
    if (!form.photo) errors.push("photo");
  }
  if (!form.drains) errors.push("drains");
  if (!form.passable) errors.push("passable");
  const distance = distanceToSpot(form, ctx.gps, ctx.spots);
  if (distance !== null && distance > NEAR_M) {
    warnings.push("far");
    if (form.distanceReason.trim().length < 3) errors.push("reason");
  }
  if (form.photo?.takenAt && ctx.now.getTime() - new Date(form.photo.takenAt).getTime() > PHOTO_OLD_H * 3600_000) {
    warnings.push("photo_old");
  }
  return { errors, warnings, distance };
}

export type Payload = Record<string, unknown> & { client_id: string; observed_at: string };

/** What the server receives. `observedAt` is kept from when the crew filled the form (offline sends keep it). */
export function buildPayload(form: FieldForm, ctx: {
  gps: Gps | null; crewId: string; zone: string; demo: boolean; trigger: Trigger; lang: "en" | "hi"; observedAt: Date; clientId: string;
}): Payload {
  const isNew = form.placeMode === "new";
  const pos = isNew ? (form.pin ?? (ctx.gps ? { lat: ctx.gps.lat, lon: ctx.gps.lon } : null)) : ctx.gps;
  return {
    client_id: ctx.clientId,
    observed_at: istIso(ctx.observedAt),
    trigger: ctx.trigger,
    location_id: isNew ? null : form.locationId,
    new_place_name: isNew ? form.newPlaceName.trim() : null,
    lat: pos?.lat ?? null, lon: pos?.lon ?? null,
    pin_lat: form.pin?.lat ?? null, pin_lon: form.pin?.lon ?? null,
    gps_accuracy_m: ctx.gps ? Math.round(ctx.gps.accuracy) : null,
    distance_reason: form.distanceReason.trim() || null,
    water: form.water,
    depth_class: form.water ? form.depth : null,
    duration_class: form.water ? form.duration : null,
    drains_blocked: form.drains, passable: form.passable,
    note: form.note.trim() || null,
    photo_b64: form.photo?.b64 ?? null,
    photo_taken_at: form.photo?.takenAt ?? null,
    photo_lat: form.photo?.lat ?? null, photo_lon: form.photo?.lon ?? null,
    reporter_id: ctx.crewId.trim(), zone: ctx.zone || null, is_demo: ctx.demo, lang: ctx.lang,
  };
}

/** ISO time in IST with its offset, e.g. 2026-07-09T10:15:00+05:30. */
export function istIso(d: Date): string {
  const ist = new Date(d.getTime() + 5.5 * 3600_000);
  return ist.toISOString().slice(0, 19) + "+05:30";
}

export function newClientId(): string {
  const c = (globalThis as { crypto?: Crypto }).crypto;
  return c && "randomUUID" in c ? c.randomUUID() : `r-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
