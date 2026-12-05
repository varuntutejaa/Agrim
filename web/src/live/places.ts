// Place search for Gurugram: Photon (komoot), an OpenStreetMap search built for type-ahead.
// Runs in the browser; only the typed text and the Gurugram box are sent.
import type { Place } from "./store";

const PHOTON = "https://photon.komoot.io";
// All of Gurugram district (OpenStreetMap relation 3577685) plus about 3 km: west, south, east, north.
const BOX = "76.62,28.17,77.27,28.57";
// Words that only say "in Gurugram": dropped on a second try when a search finds nothing.
const CITY_WORDS = /\b(gurgaon|gurugram|haryana|india|ggn)\b/gi;

type Feature = { geometry: { coordinates: [number, number] }; properties: Record<string, string | undefined> };

function toPlace(f: Feature, kind: Place["kind"]): Place {
  const p = f.properties;
  const name = p.name || p.street || "Unnamed place";
  const label = [name, p.district || p.locality, p.city || p.county].filter((x, i, a) => x && a.indexOf(x) === i).join(", ");
  return { name, label, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1], kind };
}

async function photon(q: string, signal?: AbortSignal): Promise<Place[]> {
  const url = `${PHOTON}/api/?q=${encodeURIComponent(q)}&limit=7&lang=en&bbox=${BOX}&lat=28.4595&lon=77.0266`;
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error(`search failed (${res.status})`);
  const j = (await res.json()) as { features: Feature[] };
  return j.features.map((f) => toPlace(f, "search"));
}

/** Places in Gurugram district matching the text. If nothing matches, tries again without
 *  words like "Gurgaon" (the search area is Gurugram already). */
export async function searchPlaces(q: string, signal?: AbortSignal): Promise<Place[]> {
  const hits = await photon(q, signal);
  const bare = q.replace(CITY_WORDS, " ").replace(/\s+/g, " ").trim();
  return hits.length || !bare || bare === q.trim() ? hits : photon(bare, signal);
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
