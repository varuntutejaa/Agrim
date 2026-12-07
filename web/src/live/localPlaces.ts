import { addressScore, normalizePlaceName, placeQuery, placeScore } from "./placeQuery";
import type { Place } from "./store";

type PlaceRow = [name: string, lat: number, lon: number, address: string, quality: number, aliases?: string[]];
type Name = { text: string; words: string[] };
type IndexedPlace = { row: PlaceRow; names: Name[]; address: string[] };

export function indexPlaces(rows: PlaceRow[]): IndexedPlace[] {
  return rows.map((row) => {
    const [name, , , address, , aliases = []] = row;
    return {
      row,
      names: [name, ...aliases].map((text) => placeQuery(text)),
      address: normalizePlaceName(address).split(" "),
    };
  });
}

let places: Promise<IndexedPlace[]> | undefined;

function loadPlaces() {
  places ??= fetch(`${import.meta.env.BASE_URL}layers/gurugram_places.json`)
    .then((response) => {
      if (!response.ok) throw new Error("Local place index unavailable");
      return response.json() as Promise<{ places: PlaceRow[] }>;
    })
    .then((data) => indexPlaces(data.places))
    .catch(() => {
      places = undefined;
      return [];
    });
  return places;
}

export function localPlaceHits(index: IndexedPlace[], q: string): Place[] {
  const query = placeQuery(q);
  if (query.text.length < 3) return [];
  const matches: { entry: IndexedPlace; score: number }[] = [];
  for (const entry of index) {
    let score = 0;
    for (const name of entry.names) {
      score = Math.max(score, placeScore(name.text, name.words, query) || addressScore(name, entry.address, query));
    }
    if (score) matches.push({ entry, score });
  }

  matches.sort((a, b) => b.score - a.score || b.entry.row[4] - a.entry.row[4]);
  const results: Place[] = [];
  for (const { entry } of matches) {
    const [name, lat, lon, label] = entry.row;
    const key = entry.names[0].text;
    if (results.some((p) => normalizePlaceName(p.name) === key && Math.abs(p.lat - lat) < 0.0013 && Math.abs(p.lon - lon) < 0.0015)) continue;
    results.push({ name, label, lat, lon, kind: "search", source: "overture" });
    if (results.length === 8) break;
  }
  return results;
}

export async function searchLocalIndex(q: string): Promise<Place[]> {
  const index = await loadPlaces();
  return localPlaceHits(index, q);
}
