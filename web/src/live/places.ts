// Place search for Gurugram: Photon (komoot), an OpenStreetMap search built for type-ahead.
// Runs in the browser; only the typed text and the Gurugram box are sent.
import type { Place } from "./store";

const PHOTON = "https://photon.komoot.io";
const BOX = "76.85,28.28,77.30,28.62";          // west, south, east, north: Gurugram and surroundings

type Feature = { geometry: { coordinates: [number, number] }; properties: Record<string, string | undefined> };

function toPlace(f: Feature, kind: Place["kind"]): Place {
  const p = f.properties;
  const name = p.name || p.street || "Unnamed place";
  const label = [name, p.district || p.locality, p.city || p.county].filter((x, i, a) => x && a.indexOf(x) === i).join(", ");
  return { name, label, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1], kind };
}

export async function searchPlaces(q: string, signal?: AbortSignal): Promise<Place[]> {
  const url = `${PHOTON}/api/?q=${encodeURIComponent(q)}&limit=7&lang=en&bbox=${BOX}&lat=28.4595&lon=77.0266`;
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error(`search failed (${res.status})`);
  const j = (await res.json()) as { features: Feature[] };
  return j.features.map((f) => toPlace(f, "search"));
}

/** The nearest named place to a point (for a live location or a pin), or null. */
export async function nameOf(lat: number, lon: number): Promise<string | null> {
  try {
    const res = await fetch(`${PHOTON}/reverse?lat=${lat}&lon=${lon}&lang=en&limit=1`);
    if (!res.ok) return null;
    const j = (await res.json()) as { features: Feature[] };
    return j.features[0] ? toPlace(j.features[0], "map").label : null;
  } catch {
    return null;
  }
}

/** Distance in metres between two points. */
export function metres(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const r = 6371000, rad = Math.PI / 180;
  const h = Math.sin(((bLat - aLat) * rad) / 2) ** 2 + Math.cos(aLat * rad) * Math.cos(bLat * rad) * Math.sin(((bLon - aLon) * rad) / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

export const fmtDistance = (m: number) => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`);
