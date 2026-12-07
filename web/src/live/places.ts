// Public place search combines the local district index, MCG points, and Photon's OSM index.
import { fetchMcgPoints, type McgPoint } from "./api";
import { gazetteerHits, isListedAlias, norm } from "./gazetteer";
import { searchLocalIndex } from "./localPlaces";
import { addressScore, normalizePlaceName, placeQuery, placeScore } from "./placeQuery";
import type { Place } from "./store";

const PHOTON = "https://photon.komoot.io";
// All of Gurugram district (OpenStreetMap relation 3577685) plus about 3 km: west, south, east, north.
const BOUNDS = { west: 76.62, south: 28.17, east: 77.27, north: 28.57 };
const BOX = `${BOUNDS.west},${BOUNDS.south},${BOUNDS.east},${BOUNDS.north}`;

type Feature = { geometry: { coordinates: [number, number] }; properties: Record<string, string | undefined> };

function toPlace(f: Feature, kind: Place["kind"]): Place {
  const p = f.properties;
  const name = p.name || [p.housenumber, p.street].filter(Boolean).join(" ") || "Unnamed place";
  const label = [p.district || p.locality, p.city || p.county].filter((x, i, a) => x && x !== name && a.indexOf(x) === i).join(", ");
  const approximate = ["city", "district", "locality", "county", "street", "state", "country"].includes(p.type ?? "");
  return { name, label, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1], kind, source: "osm", approximate };
}

async function photon(q: string, signal?: AbortSignal): Promise<Place[]> {
  const url = `${PHOTON}/api/?q=${encodeURIComponent(q)}&limit=7&lang=en&bbox=${BOX}&lat=28.4595&lon=77.0266`;
  const timeout = AbortSignal.timeout(4500);
  const res = await fetch(url, { signal: signal ? AbortSignal.any([signal, timeout]) : timeout });
  if (!res.ok) throw new Error(`search failed (${res.status})`);
  const j = (await res.json()) as { features: Feature[] };
  return j.features.map((f) => toPlace(f, "search")).filter((place) => inBounds(place.lat, place.lon));
}

function inBounds(lat: number, lon: number): boolean {
  return lat >= BOUNDS.south && lat <= BOUNDS.north && lon >= BOUNDS.west && lon <= BOUNDS.east;
}

/** Let a resident paste a pin from another map, even when the address is unlisted. */
export function coordinatePlace(query: string, name = "Map pin"): Place | null {
  const match = query.trim().match(/^(\d{1,2}\.\d+)\s*,\s*(\d{1,2}\.\d+)$/);
  if (!match) return null;
  const lat = Number(match[1]), lon = Number(match[2]);
  return inBounds(lat, lon) ? { name, label: `${lat}, ${lon}`, lat, lon, kind: "map" } : null;
}

let mcgList: Promise<McgPoint[]> | null = null;
const mcgPoints = () => (mcgList ??= fetchMcgPoints().then((f) => f.points).catch(() => { mcgList = null; return []; }));

/** MCG waterlogging points whose name or landmark has a word starting with the typed text. */
export function mcgHits(points: McgPoint[], q: string, limit = 3): Place[] {
  const n = normalizePlaceName(q);
  if (n.length < 3) return [];
  return points.filter((p) => ` ${normalizePlaceName(p.name)} ${normalizePlaceName(p.landmark || "")}`.includes(` ${n}`)).slice(0, limit)
    .map((p) => ({ name: p.name, label: `MCG waterlogging point${p.landmark && p.landmark !== p.name ? ` · ${p.landmark}` : ""}`,
      lat: p.lat, lon: p.lon, kind: "mcg" as const, ref: p.id, approximate: p.gps_status === "approximate" }));
}

/** One list: no place twice (same name within about 150 m). */
export function merge(...lists: Place[][]): Place[] {
  const out: Place[] = [];
  for (const p of lists.flat()) {
    if (!out.some((o) => norm(o.name) === norm(p.name) && metres(o.lat, o.lon, p.lat, p.lon) < 150)) out.push(p);
  }
  return out;
}

export type SearchResult = { hits: Place[]; online: boolean };   // online: Photon answered

/** Return local matches as soon as they are available, then merge any online matches. */
export async function searchPlaces(q: string, opts: {
  signal?: AbortSignal; approxWord?: string; approximate?: boolean; pinName?: string;
  onResults?: (places: Place[]) => void;
} = {}): Promise<SearchResult> {
  const { signal, approxWord, approximate = true, pinName, onResults } = opts;
  const pin = coordinatePlace(q, pinName);
  if (pin) return { hits: [pin], online: true };
  const query = placeQuery(q);
  if (query.text.length < 3) return { hits: [], online: true };
  const curated = approximate ? gazetteerHits(q, approxWord) : [];
  const rank = (place: Place) => {
    const name = placeQuery(place.name);
    return placeScore(name.text, name.words, query) || addressScore(name, placeQuery(place.label).words, query);
  };
  let localHits: Place[] = [];
  let remoteHits: Place[] = [];
  const combined = () => {
    const ranked = [...localHits, ...remoteHits].filter((place) => !isListedAlias(place.name, curated))
      .map((place) => ({ place, score: rank(place) }))
      .sort((a, b) => b.score - a.score).map(({ place }) => place);
    return merge(curated, ranked).slice(0, 8);
  };
  const publish = () => { if (!signal?.aborted) onResults?.(combined()); };
  const local = Promise.all([
    searchLocalIndex(q),
    mcgPoints().then((pts) => mcgHits(approximate ? pts : pts.filter((p) => p.gps_status !== "approximate"), q)),
  ]).then(([indexed, mcg]) => {
    localHits = [...indexed, ...mcg];
    publish();
  });
  const [, online] = await Promise.all([
    local,
    photon(query.text, signal).then((hits) => {
      remoteHits = hits;
      publish();
      return true;
    }, (e) => {
      if (e?.name === "AbortError") throw e;
      return false;
    }),
  ]);
  return { hits: combined(), online };
}

/** The nearest named place to a point (for a live location or a pin), or null. */
export async function nameOf(lat: number, lon: number): Promise<string | null> {
  try {
    const res = await fetch(`${PHOTON}/reverse?lat=${lat}&lon=${lon}&lang=en&limit=1`);
    if (!res.ok) return null;
    const j = (await res.json()) as { features: Feature[] };
    if (!j.features[0]) return null;
    const place = toPlace(j.features[0], "map");
    return [place.name, place.label].filter(Boolean).join(", ");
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
