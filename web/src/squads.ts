// Pump squads in the Map's simulator mode: after the simulated forecast, send a
// squad to each of the hotspots most likely to flood, from the nearest base by road.
// Routes are precomputed by pipeline/squad_routes.py (web/public/layers/squad_routes.json).
import type { HotspotRisk, RiskLevel } from "./types";

export type SquadRoute = { km: number; min: number; coords: [number, number][] };
export type SquadData = {
  meta: { speed_kmh: number; note: string; illustrative_bases: boolean };
  bases: { id: string; name: string; lon: number; lat: number }[];
  routes: Record<string, Record<string, SquadRoute>>;   // base id -> hotspot id -> route
};
export type Assignment = {
  n: number; hotspotId: string; name: string; level: RiskLevel; score: number;
  baseId: string; baseName: string; km: number; min: number; coords: [number, number][];
};

const RANK: Record<RiskLevel, number> = { red: 0, amber: 1, green: 2 };

/**
 * The top `squads` hotspots by simulated risk (High before Medium, then by score),
 * each with the base that reaches it soonest by road. Green hotspots get no squad.
 * A base can send more than one squad (the real number per depot isn't published).
 */
export function assignSquads(hotspots: HotspotRisk[], data: SquadData, squads: number): Assignment[] {
  const targets = hotspots
    .filter((h): h is Extract<HotspotRisk, { scored: true }> => h.scored && h.windows.next_24h.level !== "green")
    .sort((a, b) => RANK[a.windows.next_24h.level] - RANK[b.windows.next_24h.level]
      || b.windows.next_24h.score - a.windows.next_24h.score)
    .slice(0, squads);
  const out: Assignment[] = [];
  for (const h of targets) {
    let best: { id: string; name: string; r: SquadRoute } | null = null;
    for (const b of data.bases) {
      const r = data.routes[b.id]?.[h.id];
      if (r && (!best || r.min < best.r.min || (r.min === best.r.min && r.km < best.r.km))) best = { id: b.id, name: b.name, r };
    }
    if (!best) continue;
    const w = h.windows.next_24h;
    out.push({ n: out.length + 1, hotspotId: h.id, name: h.name, level: w.level, score: w.score,
      baseId: best.id, baseName: best.name, km: best.r.km, min: best.r.min, coords: best.r.coords });
  }
  return out;
}

/** The routes, bases and numbered targets as one GeoJSON for the map. */
export function squadGeoJSON(a: Assignment[], data: SquadData | null): GeoJSON.FeatureCollection {
  if (!data) return { type: "FeatureCollection", features: [] };
  const used = new Set(a.map((x) => x.baseId));
  return {
    type: "FeatureCollection",
    features: [
      ...a.map((x) => ({ type: "Feature" as const, geometry: { type: "LineString" as const, coordinates: x.coords },
        properties: { kind: "route", n: x.n } })),
      ...data.bases.map((b) => ({ type: "Feature" as const, geometry: { type: "Point" as const, coordinates: [b.lon, b.lat] },
        properties: { kind: "base", name: b.name, used: used.has(b.id) } })),
      ...a.map((x) => ({ type: "Feature" as const,
        geometry: { type: "Point" as const, coordinates: x.coords[x.coords.length - 1] },
        properties: { kind: "target", n: String(x.n) } })),
    ],
  };
}
