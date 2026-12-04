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

// Which basemap the map uses: "satellite" (Esri World Imagery under the place names,
// since 4 Dec 2026) or "light" (the recoloured street map above).
export const BASEMAP: "satellite" | "light" = "satellite";
const SAT = BASEMAP === "satellite";

// Drainage lines on the map and in its key: bright enough to read on satellite imagery.
export const LINES = {
  flow: SAT ? "#ffffff" : MAP.muted,          // hotspot-to-hotspot paths that carry no risk
  water: SAT ? "#4fc3f7" : MAP.water,         // flow lines from ground height, catchments
  drain: SAT ? "#26e0c8" : MAP.drain,         // mapped (OpenStreetMap) drains
  canal: SAT ? "#ffd27a" : MAP.canal,
  highlight: SAT ? "#ffe14d" : MAP.ink,       // paths into and out of the selected hotspot
  arrow: SAT ? "#ffffff" : MAP.ink,
  streamOpacity: SAT ? [0.35, 0.85] : [0.14, 0.45],
} as const;
