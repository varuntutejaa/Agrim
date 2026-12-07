// Well-known Gurugram places that OpenStreetMap (and so the map search) doesn't have yet.
// These pins come from published location maps or the centre of the listed neighbourhood.
// They are approximate and should not be used as exact reporting locations.
import type { Place } from "./store";
import { normalizePlaceName } from "./placeQuery";

type Entry = {
  name: string;
  aliases: string[];          // other names people type (lower case)
  area: string;               // the sector or village it is in
  lat: number; lon: number;
  source: string;
};

export const GAZETTEER: Entry[] = [
  {
    name: "Great Lakes Institute of Management, Gurugram",
    aliases: ["great lakes", "great lakes institute", "great lakes institute of management", "glim", "great lakes gurgaon", "great lakes gurugram"],
    area: "Bilaspur Chowk",
    lat: 28.284208, lon: 76.871466,
    source: "https://www.greatlakes.edu.in/gurgaon/contact (embedded campus map)",
  },
  {
    name: "Shapoorji Pallonji Joyville",
    aliases: ["joyville", "joy ville", "sp joyville", "shapoorji joyville", "shapoorji pallonji joyville", "joyville gurugram", "joyville gurgaon"],
    area: "Sector 102",
    lat: 28.48068, lon: 76.97481,
    source: "https://dwello.in/project/shapoorji-joyville-by-shapoorji-pallonji-at-sector-102_73b88db4-1061-4f26-9e6e-ee0c221c22e3/directions",
  },
  {
    name: "DLF The Camellias",
    aliases: ["camellias", "the camellias", "dlf camellias", "dlf the camellias"],
    area: "Sector 42",
    lat: 28.4558973, lon: 77.1084759,   // OpenStreetMap: Sector 42 (relation 3586296)
    source: "https://www.homebazaar.com/dlf-the-camellias-sector-42-gurgaon-858 (Sector 42, Golf Course Road)",
  },
  {
    name: "Management Development Institute (MDI), Gurugram",
    aliases: ["mdi", "mdi gurgaon", "mdi gurugram", "management development institute"],
    area: "Sukhrali, Sector 17",
    lat: 28.4761516, lon: 77.0609543,   // OpenStreetMap: Sukhrali (relation 3578884)
    source: "https://mdi.ac.in (Mehrauli Road, Sukhrali, Gurugram 122007)",
  },
];

/** Lower case, no punctuation, single spaces. */
export const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9ऀ-ॿ]+/g, " ").trim();

/** Gazetteer places whose name or another name is in the typed text as whole words
 *  ("joyville sector 102"; not "admin" for "mdi"), or starts a word of it ("great la"). */
export function gazetteerHits(q: string, approxWord = "approximate"): Place[] {
  const n = norm(q);
  if (n.length < 3) return [];
  const sector = normalizePlaceName(q).match(/\bsector \d+[a-z]?\b/)?.[0];
  const match = (a: string) => a === n || ` ${n} `.includes(` ${a} `) || (n.length >= 4 && ` ${a}`.includes(` ${n}`));
  return GAZETTEER.filter((e) => (!sector || ` ${normalizePlaceName(e.area)} `.includes(` ${sector} `)) && [norm(e.name), ...e.aliases].some(match))
    .map((e) => ({ name: e.name, label: `${e.area}, Gurugram · ${approxWord}`, lat: e.lat, lon: e.lon, kind: "search", approximate: true }));
}

/** A verified listing takes precedence over the same named place at conflicting dataset pins. */
export function isListedAlias(name: string, listed: Place[]): boolean {
  const normalized = normalizePlaceName(name);
  return GAZETTEER.some((entry) => listed.some((place) => place.name === entry.name)
    && [entry.name, ...entry.aliases].some((alias) => normalizePlaceName(alias) === normalized));
}
