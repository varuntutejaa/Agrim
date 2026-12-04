// Colours for the map. MapLibre can't read CSS variables, so these are copies of
// the tokens in tokens.css and index.css. Change both together.
export const MAP = {
  paper: "#ffffff",      // --color-paper
  paper3: "#ffffff",     // halo and stroke around marks, so dots stand out on the light map
  ink: "#1a1f29",        // --color-ink
  ink2: "#3b4452",       // --color-ink-2
  muted: "#5e6878",      // --color-muted
  red: "#d32f2f",        // risk High (a touch brighter than the text red, for dots)
  amber: "#f59e0b",      // risk Medium (dots); the text amber is darker for contrast
  green: "#2e9e4f",      // risk Low
  none: "#9aa3af",       // --color-risk-none
  water: "#1d6fb8",      // --color-water
  drain: "#0e8c8c",      // --color-drain
  canal: "#a07a43",      // --color-canal
  // The basemap, kept light and quiet so the risk dots carry the colour.
  base: {
    background: "#f4f6f8",
    land: "#f4f6f8",
    water: "#cfe3f5",
    waterLine: "#a9c8e6",
    building: "#e3e7ec",
    green: "#e2efdf",
    boundary: "#aab3bf",
    casing: "#d3d9e1",
    road: "#ffffff",
    roadMajor: "#fde7c2",
    label: "#5e6878",
  },
  // Forecast rain on the grid, light to deep blue.
  rain: ["#d6e8f7", "#9cc6ea", "#4f97d1", "#1d5fa6"],
} as const;

// Basemap: "satellite" (Esri World Imagery under the place names, the default since
// 4 Dec 2026) or "light" (the recoloured street map above). The Map's layer box switches it.
export type Basemap = "satellite" | "light";
export const BASEMAP: Basemap = "satellite";

// Drainage lines on the map and in its key: bright on satellite imagery, quiet on the street map.
export function linesFor(kind: Basemap) {
  const sat = kind === "satellite";
  return {
    flow: sat ? "#ffffff" : MAP.muted,          // hotspot-to-hotspot paths that carry no risk
    water: sat ? "#4fc3f7" : MAP.water,         // flow lines from ground height, catchments
    drain: sat ? "#26e0c8" : MAP.drain,         // mapped (OpenStreetMap) drains
    canal: sat ? "#ffd27a" : MAP.canal,
    highlight: sat ? "#ffe14d" : MAP.ink,       // paths into and out of the selected hotspot
    arrow: sat ? "#ffffff" : MAP.ink,
    streamOpacity: (sat ? [0.35, 0.85] : [0.14, 0.45]) as [number, number],
    label: sat ? { text: "#ffffff", halo: "rgba(0, 0, 0, 0.8)", font: "Noto Sans Bold" }
               : { text: MAP.ink, halo: MAP.paper3, font: "Noto Sans Regular" },
    ring: sat ? { colour: "#ffffff", width: 2.5 } : { colour: MAP.ink, width: 1.5 },
  };
}
export const LINES = linesFor(BASEMAP);

// Extra layers on the Map (layer box). Colours chosen to read on both basemaps.
export const LAYER_COLORS = {
  osmDrain: "#00e5ff",       // OpenStreetMap drains and culverts
  lostWater: "#d500f9",      // water bodies of 1984 built over by 2021
  underpass: "#ffffff",      // marker fill; ring in ink
  squadRoute: "#ffd600",     // simulator: pump-squad routes (dark casing underneath)
  squadCasing: "#1a1f29",
  squadBase: "#0b3d91",      // navy, as the site's accent
  xFactor: ["#ffeda0", "#feb24c", "#f03b20", "#a50026"],   // same ramp as model/x_factor.py
} as const;
