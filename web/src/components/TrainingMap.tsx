// The Map page: the hotspot training table on a satellite map, and nothing else.
// One row per MCG waterlogging hotspot and hour, 20 columns (pipeline/training_table.py
// builds the file from MCG's hotspot list and public data sources). Pick a time step and an hour, colour the points by any column,
// click a point for its full row, or open the whole table underneath.
import maplibregl from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Lang } from "../i18n";

type Num = number | null;
type Column = { key: string; type: string; unit: string; source: string; why: string };
type Hotspot = {
  hotspot_id: string; hotspot_name: string; latitude: number; longitude: number;
  ward: string | null; zone: string | null; landmark: string; cause: string; source_gps: string; note: string;
  linked_agrim_hotspots: string[];
  gps_status: "as printed" | "corrected" | "approximate"; gps_note: string;
  elevation_m: Num; relative_elevation_m: Num; slope_deg: Num; impervious_pct: Num; dist_to_drain_m: Num; is_underpass: Num;
};
type Step = {
  key: string; kind: "latest" | "report_day"; date: string; hours: string[]; start_hour: number; source: string;
  reports: number; points_labelled_1?: number;
  flood_reported: Record<string, Num>; hist_report_count: Record<string, Num>;
  // Rain and soil per model cell (nearby points share a 9 km cell), and each point's cell.
  cells: Record<string, Record<string, Num[]>>; cell_of: Record<string, string>;
};
type Table = {
  meta: {
    built_at: string; label_rule: string; timestamp_rule: string; check_rule: string; hotspot_source: string; link_m: number;
    points_covered_by_reports: number; skipped: { id: string; name: string; gps: string; why: string }[]; sources: string[];
  };
  columns: Column[]; hotspots: Hotspot[]; steps: Step[];
};
type Row = Record<string, string | number | null>;

const SAT = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SAT_CREDIT = "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community";
// Yellow to brown (low to high), readable on satellite imagery.
const RAMP = ["#fff7bc", "#fee391", "#fec44f", "#fe9929", "#ec7014", "#cc4c02", "#8c2d04"];
const NONE = "#9aa0a6";
const NOT_COLOURABLE = new Set(["hotspot_id", "hotspot_name", "latitude", "longitude", "timestamp"]);
const GROUPS: [string, string[]][] = [
  ["identity", ["hotspot_id", "hotspot_name", "latitude", "longitude", "timestamp"]],
  ["rain", ["rain_1h_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm", "burst_ratio", "soil_moisture_0_7cm"]],
  ["ground", ["elevation_m", "relative_elevation_m", "slope_deg", "impervious_pct", "dist_to_drain_m", "is_underpass"]],
  ["history", ["hist_report_count", "flood_reported"]],
];

const TEXT = {
  en: {
    title: "Training table", sub: "MCG's waterlogging hotspots · one row per hotspot and hour · 20 columns",
    step: "Time step", latest: (d: string) => `Latest 24 hours (to ${d})`, day: (d: string, n: number) => `${d} · ${n} report${n === 1 ? "" : "s"}`,
    hour: "Hour", play: "Play the day", pause: "Pause", prev: "Previous hour", next: "Next hour",
    colour: "Colour points by", showTable: "Show the table", hideTable: "Hide the table", download: "Download CSV",
    close: "Close", row: "Row", hint: "Click a point to see its full row.", loading: "Loading the table…",
    failed: "Couldn't load the table. Build it with: python -m pipeline.training_table",
    groups: { identity: "Identity", rain: "Rain and soil", ground: "Ground", history: "History and label" } as Record<string, string>,
    mcg: "From the MCG list (not a training column)", ward: "Ward", zone: "Zone", landmark: "Landmark", cause: "Cause (MCG)",
    gps: "GPS as printed", linked: (m: number) => `Agrim hotspots with reports within ${m} m`, none: "none",
    gpsCheck: "GPS check", asPrinted: "As printed", corrected: "Corrected typo", approximate: "Approximate place",
    approxKey: "White ring = approximate place (village or sector centre), not the exact spot",
    leftOut: (n: number) => `${n} list entries not shown (missing or wrong GPS)`,
    yes: "1 = reported", no: "0 = no report that day", blank: "blank = no report covers it",
    cells: "Rain comes from 9 km model cells, so nearby hotspots share values.",
    rule: (m: number) => `flood_reported: 1 = an accepted report names an Agrim hotspot within ${m} m on that date; 0 = covered, but no report that day (not proof it stayed dry); blank = no reported hotspot within ${m} m, or not known yet.`,
    built: "Built", sources: "Sources", rows: (n: number) => `${n} rows`, low: "low", high: "high",
  },
  hi: {
    title: "ट्रेनिंग टेबल", sub: "MCG के जलभराव हॉटस्पॉट · हर हॉटस्पॉट और हर घंटे की एक पंक्ति · 20 कॉलम",
    step: "समय", latest: (d: string) => `पिछले 24 घंटे (${d} तक)`, day: (d: string, n: number) => `${d} · ${n} रिपोर्ट`,
    hour: "घंटा", play: "दिन चलाएँ", pause: "रोकें", prev: "पिछला घंटा", next: "अगला घंटा",
    colour: "बिंदुओं का रंग", showTable: "टेबल दिखाएँ", hideTable: "टेबल छिपाएँ", download: "CSV डाउनलोड करें",
    close: "बंद करें", row: "पंक्ति", hint: "पूरी पंक्ति देखने के लिए किसी बिंदु पर क्लिक करें।", loading: "टेबल लोड हो रही है…",
    failed: "टेबल लोड नहीं हुई। इसे बनाएँ: python -m pipeline.training_table",
    groups: { identity: "पहचान", rain: "बारिश और मिट्टी", ground: "ज़मीन", history: "इतिहास और लेबल" } as Record<string, string>,
    mcg: "MCG सूची से (ट्रेनिंग कॉलम नहीं)", ward: "वार्ड", zone: "ज़ोन", landmark: "पहचान का स्थान", cause: "कारण (MCG)",
    gps: "छपा हुआ GPS", linked: (m: number) => `${m} मी. के अंदर रिपोर्ट वाले Agrim हॉटस्पॉट`, none: "कोई नहीं",
    gpsCheck: "GPS जाँच", asPrinted: "जैसा छपा", corrected: "टाइपो ठीक किया", approximate: "अनुमानित जगह",
    approxKey: "सफ़ेद घेरा = अनुमानित जगह (गाँव या सेक्टर का केंद्र), सटीक जगह नहीं",
    leftOut: (n: number) => `सूची की ${n} जगहें नहीं दिखाई गईं (GPS नहीं है या ग़लत है)`,
    yes: "1 = रिपोर्ट मिली", no: "0 = उस दिन रिपोर्ट नहीं", blank: "खाली = कोई रिपोर्ट इसे नहीं छूती",
    cells: "बारिश 9 किमी के मॉडल सेल से है, इसलिए पास के हॉटस्पॉट के मान एक जैसे हैं।",
    rule: (m: number) => `flood_reported: 1 = उस तारीख़ की मंज़ूर रिपोर्ट में ${m} मी. के अंदर का Agrim हॉटस्पॉट है; 0 = रिपोर्ट वाला हॉटस्पॉट पास है, पर उस दिन रिपोर्ट नहीं (इसका मतलब यह नहीं कि पानी नहीं भरा); खाली = ${m} मी. के अंदर रिपोर्ट वाला हॉटस्पॉट नहीं, या अभी पता नहीं।`,
    built: "बनाई गई", sources: "स्रोत", rows: (n: number) => `${n} पंक्तियाँ`, low: "कम", high: "ज़्यादा",
  },
};

const fmtDay = (iso: string) => new Date(`${iso.slice(0, 10)}T12:00:00+05:30`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const fmtHour = (h: string) => `${fmtDay(h)}, ${h.slice(11, 16)} IST`;

/** The full 20-column row for one hotspot at one hour of a step. */
function rowFor(h: Hotspot, step: Step, k: number): Row {
  const d = step.cells[step.cell_of[h.hotspot_id]] ?? {};
  const at = (c: string) => d[c]?.[k] ?? null;
  return {
    hotspot_id: h.hotspot_id, hotspot_name: h.hotspot_name, latitude: h.latitude, longitude: h.longitude,
    timestamp: `${step.hours[k]}+05:30`,
    rain_1h_mm: at("rain_1h_mm"), rain_3h_mm: at("rain_3h_mm"), rain_6h_mm: at("rain_6h_mm"), rain_24h_mm: at("rain_24h_mm"),
    rain_48h_mm: at("rain_48h_mm"), burst_ratio: at("burst_ratio"), soil_moisture_0_7cm: at("soil_moisture_0_7cm"),
    elevation_m: h.elevation_m, relative_elevation_m: h.relative_elevation_m, slope_deg: h.slope_deg,
    impervious_pct: h.impervious_pct, dist_to_drain_m: h.dist_to_drain_m, is_underpass: h.is_underpass,
    hist_report_count: step.hist_report_count[h.hotspot_id] ?? null, flood_reported: step.flood_reported[h.hotspot_id] ?? null,
  };
}

function show(v: Row[string], col?: Column) {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") return col && col.unit && !["0/1", "°", "IST"].includes(col.unit) ? `${v} ${col.unit}` : String(v);
  if (col?.key === "timestamp") return fmtHour(String(v));
  return String(v);
}

const isBinary = (key: string) => key === "is_underpass" || key === "flood_reported";

function colourOf(v: Row[string], key: string, lo: number, hi: number) {
  if (v === null || typeof v !== "number") return NONE;
  if (isBinary(key)) return v === 1 ? "#d7263d" : "#ffffff";
  const t = hi > lo ? (v - lo) / (hi - lo) : 0.5;
  return RAMP[Math.max(0, Math.min(RAMP.length - 1, Math.round(t * (RAMP.length - 1))))];
}

function csvFor(table: Table, step: Step) {
  const keys = table.columns.map((c) => c.key);
  const esc = (v: Row[string]) => (v === null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  const lines = [keys.join(",")];
  step.hours.forEach((_, k) => table.hotspots.forEach((h) => { const r = rowFor(h, step, k); lines.push(keys.map((c) => esc(r[c])).join(",")); }));
  return lines.join("\n");
}

export default function TrainingMap({ lang, focus }: { lang: Lang; focus?: string | null }) {
  const s = TEXT[lang];
  const [table, setTable] = useState<Table | null>(null);
  const [failed, setFailed] = useState(false);
  const [stepKey, setStepKey] = useState<string | null>(null);
  const [hour, setHour] = useState(0);
  const [colourBy, setColourBy] = useState("rain_3h_mm");
  const [selected, setSelected] = useState<string | null>(focus ?? null);
  const [tableOpen, setTableOpen] = useState(false);
  const [playing, setPlaying] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}layers/training_table.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((t: Table) => {
        setTable(t);
        // Open on the report day with the most reports (newest if tied), at its wettest hour.
        const days = t.steps.filter((x) => x.kind === "report_day");
        const first = days.reduce<Step | null>((best, x) => (!best || x.reports > best.reports ? x : best), null) ?? t.steps[0];
        setStepKey(first.key);
        setHour(first.start_hour);
      })
      .catch(() => setFailed(true));
  }, []);

  const step = table?.steps.find((x) => x.key === stepKey) ?? null;
  const columns = useMemo(() => new Map((table?.columns ?? []).map((c) => [c.key, c])), [table]);
  const rows = useMemo(() => (table && step ? table.hotspots.map((h) => rowFor(h, step, hour)) : []), [table, step, hour]);
  // Colour scale over the whole step (all 24 hours), so moving the hour shows real change.
  const [lo, hi] = useMemo(() => {
    if (!table || !step) return [0, 1];
    const vals: number[] = [];
    step.hours.forEach((_, k) => table.hotspots.forEach((h) => { const v = rowFor(h, step, k)[colourBy]; if (typeof v === "number") vals.push(v); }));
    return vals.length ? [Math.min(...vals), Math.max(...vals)] : [0, 1];
  }, [table, step, colourBy]);

  // Play: step through the day's hours.
  useEffect(() => {
    if (!playing || !step) return;
    const t = setInterval(() => setHour((h) => (h + 1) % step.hours.length), 700);
    return () => clearInterval(t);
  }, [playing, step]);

  // The map: satellite imagery, the hotspot points and their labels.
  useEffect(() => {
    if (!box.current) return;
    const m = new maplibregl.Map({
      container: box.current,
      style: {
        version: 8, glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
        sources: { sat: { type: "raster", tiles: [SAT], tileSize: 256, maxzoom: 19, attribution: SAT_CREDIT } },
        layers: [{ id: "sat", type: "raster", source: "sat" }],
      },
      center: [77.045, 28.455], zoom: 11.4, attributionControl: false,
    });
    // Bottom left, so Agrim Sathi's button can sit at the bottom right.
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-left");
    m.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");
    m.on("load", () => {
      m.addSource("rows", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "rows-ring", type: "circle", source: "rows", filter: ["==", ["get", "sel"], 1],
        paint: { "circle-radius": 12, "circle-color": "transparent", "circle-stroke-color": "#ffffff", "circle-stroke-width": 3 } });
      m.addLayer({ id: "rows", type: "circle", source: "rows",
        paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, 5, 15, 9], "circle-color": ["get", "color"],
          "circle-stroke-color": ["case", ["==", ["get", "approx"], 1], "#ffffff", "#1b1b1b"],
          "circle-stroke-width": ["case", ["==", ["get", "approx"], 1], 2.5, 1.2] } });
      m.addLayer({ id: "rows-label", type: "symbol", source: "rows",
        // Zoomed out: just the value. Zoomed in: the place name too.
        layout: { "text-field": ["step", ["zoom"], ["get", "value"], 14, ["get", "label"]], "text-font": ["Noto Sans Bold"],
          "text-size": ["step", ["zoom"], 10.5, 14, 12], "text-offset": [0, 0.9],
          "text-anchor": "top", "text-max-width": 14, "text-allow-overlap": false },
        paint: { "text-color": "#ffffff", "text-halo-color": "#111111", "text-halo-width": 1.6 } });
      m.on("click", "rows", (e) => { const id = e.features?.[0]?.properties?.id; if (id) setSelected(String(id)); });
      m.on("mouseenter", "rows", () => { m.getCanvas().style.cursor = "pointer"; });
      m.on("mouseleave", "rows", () => { m.getCanvas().style.cursor = ""; });
      setReady(true);
    });
    mapRef.current = m;
    return () => { m.remove(); mapRef.current = null; };
  }, []);

  // Fit the hotspots once the table is in.
  useEffect(() => {
    const m = mapRef.current;
    if (!m || !ready || !table) return;
    const lons = table.hotspots.map((h) => h.longitude), lats = table.hotspots.map((h) => h.latitude);
    m.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
      { padding: { top: 40, bottom: 40, left: 390, right: 40 }, duration: 0 });
  }, [ready, table]);

  const approxIds = useMemo(() => new Set((table?.hotspots ?? []).filter((h) => h.gps_status === "approximate").map((h) => h.hotspot_id)), [table]);

  // Points: colour and label from the chosen column at the chosen hour.
  useEffect(() => {
    const m = mapRef.current;
    if (!m || !ready || !table) return;
    const col = columns.get(colourBy);
    const fc: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: rows.map((r) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [Number(r.longitude), Number(r.latitude)] },
        properties: { id: r.hotspot_id, sel: r.hotspot_id === selected ? 1 : 0, color: colourOf(r[colourBy], colourBy, lo, hi),
          approx: approxIds.has(String(r.hotspot_id)) ? 1 : 0,
          // No value: no number on the map (the grey point and the table say it is blank).
          value: r[colourBy] === null ? "" : show(r[colourBy], col),
          label: r[colourBy] === null ? String(r.hotspot_name) : `${r.hotspot_name}\n${show(r[colourBy], col)}` },
      })),
    };
    (m.getSource("rows") as maplibregl.GeoJSONSource | undefined)?.setData(fc);
  }, [ready, table, rows, colourBy, selected, lo, hi, columns, approxIds]);

  if (failed) return <div className="grid h-full place-items-center bg-paper-2 p-6 text-[15px] text-ink-2">{s.failed}</div>;

  const selRow = rows.find((r) => r.hotspot_id === selected) ?? null;
  const colour = columns.get(colourBy);
  const download = () => {
    if (!table || !step) return;
    const url = URL.createObjectURL(new Blob([csvFor(table, step)], { type: "text/csv" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `agrim_training_table_${step.key}.csv` });
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="relative h-full w-full">
      {/* MapLibre's stylesheet sets position: relative on the map box, so the sizing goes on a wrapper. */}
      <div className="absolute inset-0"><div ref={box} className="h-full w-full" role="application" aria-label={s.title} /></div>

      {/* Controls: time step, hour, colour by, legend. */}
      <section aria-label={s.title} className="absolute left-4 top-4 z-10 w-[350px] rounded-card border border-rule bg-paper/95 p-4 shadow-lg backdrop-blur">
        <h2 className="text-[17px] font-bold text-accent">{s.title}</h2>
        <p className="mt-0.5 text-[12.5px] text-ink-2">{s.sub}</p>
        {!table || !step ? <p className="mt-3 text-[14px] text-muted">{s.loading}</p> : (
          <>
            <label className="mt-3 block">
              <span className="label">{s.step}</span>
              <select className="field mt-1 w-full text-[14px]" value={step.key}
                onChange={(e) => { const nx = table.steps.find((x) => x.key === e.target.value)!; setStepKey(nx.key); setHour(nx.start_hour); setPlaying(false); }}>
                {table.steps.map((x) => (
                  <option key={x.key} value={x.key}>{x.kind === "latest" ? s.latest(fmtHour(x.hours[x.hours.length - 1])) : s.day(fmtDay(x.date), x.reports)}</option>
                ))}
              </select>
            </label>
            <div className="mt-3">
              <div className="flex items-center justify-between">
                <span className="label">{s.hour}</span>
                <span className="text-[13px] font-semibold tabular-nums">{fmtHour(step.hours[hour])}</span>
              </div>
              <div className="mt-1 flex items-center gap-2">
                <button type="button" className="btn btn--sm px-2" aria-label={s.prev} onClick={() => { setPlaying(false); setHour((h) => Math.max(0, h - 1)); }}>‹</button>
                <input type="range" min={0} max={step.hours.length - 1} value={hour} aria-label={s.hour} className="min-w-0 flex-1 accent-[var(--color-accent)]"
                  onChange={(e) => { setPlaying(false); setHour(Number(e.target.value)); }} />
                <button type="button" className="btn btn--sm px-2" aria-label={s.next} onClick={() => { setPlaying(false); setHour((h) => Math.min(step.hours.length - 1, h + 1)); }}>›</button>
                <button type="button" className={`btn btn--sm ${playing ? "btn--primary" : ""}`} onClick={() => setPlaying((p) => !p)}>{playing ? s.pause : s.play}</button>
              </div>
            </div>
            <label className="mt-3 block">
              <span className="label">{s.colour}</span>
              <select className="field mt-1 w-full font-mono text-[13.5px]" value={colourBy} onChange={(e) => setColourBy(e.target.value)}>
                {table.columns.filter((c) => !NOT_COLOURABLE.has(c.key)).map((c) => <option key={c.key} value={c.key}>{c.key}</option>)}
              </select>
            </label>
            <p className="mt-1 text-[12px] leading-snug text-ink-2">{colour?.why}</p>
            {/* Legend */}
            <div className="mt-2 text-[12px]">
              {isBinary(colourBy) ? (
                <div className="flex flex-wrap gap-x-3 gap-y-1">
                  <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-full border border-ink" style={{ background: "#d7263d" }} />{colourBy === "flood_reported" ? s.yes : "1"}</span>
                  <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-full border border-ink bg-white" />{colourBy === "flood_reported" ? s.no : "0"}</span>
                  {colourBy === "flood_reported" && <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-full border border-ink" style={{ background: NONE }} />{s.blank}</span>}
                </div>
              ) : (
                <>
                  <div className="h-2.5 rounded-full" style={{ background: `linear-gradient(90deg, ${RAMP.join(",")})` }} />
                  <div className="mt-0.5 flex justify-between tabular-nums text-ink-2">
                    <span>{show(lo, colour)} ({s.low})</span><span>{show(hi, colour)} ({s.high})</span>
                  </div>
                </>
              )}
            </div>
            {(colourBy === "flood_reported" || step.kind === "report_day") && <p className="mt-2 text-[11.5px] leading-snug text-muted">{s.rule(table.meta.link_m)}</p>}
            {approxIds.size > 0 && <p className="mt-1 text-[11.5px] leading-snug text-muted">{s.approxKey}</p>}
            {colourBy.startsWith("rain") || colourBy === "burst_ratio" || colourBy === "soil_moisture_0_7cm"
              ? <p className="mt-1 text-[11.5px] leading-snug text-muted">{s.cells}</p> : null}
            <div className="mt-3 flex items-center justify-between gap-2">
              <button type="button" className="btn btn--sm btn--primary" onClick={() => setTableOpen((o) => !o)}>
                {tableOpen ? s.hideTable : s.showTable} ({s.rows(rows.length)})
              </button>
              {!selected && <span className="text-[12px] text-muted">{s.hint}</span>}
            </div>
            {table.meta.skipped.length > 0 && (
              <details className="mt-2 text-[12px]">
                <summary className="cursor-pointer text-ink-2">{s.leftOut(table.meta.skipped.length)}</summary>
                <ul className="mt-1 max-h-40 space-y-1 overflow-y-auto pr-1">
                  {table.meta.skipped.map((x) => (
                    <li key={x.id} className="leading-snug"><b className="font-mono">{x.id}</b> {x.name}{x.gps && <> · <span className="font-mono">{x.gps}</span></>}<br /><span className="text-muted">{x.why}</span></li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
      </section>

      {/* The selected hotspot's full row. */}
      {table && step && selRow && (
        <aside aria-label={`${s.row}: ${selRow.hotspot_name}`}
          className={`absolute right-4 top-4 z-10 w-[380px] overflow-y-auto rounded-card border border-rule bg-paper/95 shadow-lg backdrop-blur ${tableOpen ? "bottom-[calc(40%+1rem)]" : "bottom-12"}`}>
          <div className="sticky top-0 flex items-start justify-between gap-2 border-b border-rule bg-paper px-4 py-3">
            <div>
              <p className="label">{s.row}</p>
              <h2 className="text-[17px] font-bold leading-tight">{selRow.hotspot_name}</h2>
              <p className="text-[12.5px] text-ink-2">{fmtHour(step.hours[hour])}</p>
            </div>
            <button type="button" className="btn btn--sm" onClick={() => setSelected(null)}>{s.close}</button>
          </div>
          <div className="px-4 pb-4">
            {GROUPS.map(([g, keys]) => (<div key={g}>
              <section className="mt-3">
                <h3 className="text-[12px] font-bold uppercase tracking-wide text-muted">{s.groups[g]}</h3>
                <dl className="mt-1 divide-y divide-rule">
                  {keys.map((k) => {
                    const c = columns.get(k);
                    const can = !NOT_COLOURABLE.has(k);
                    return (
                      <div key={k} className={`py-1.5 ${k === colourBy ? "bg-accent-soft/60" : ""}`} title={c?.why}>
                        <div className="flex items-baseline justify-between gap-3">
                          <dt className="font-mono text-[12.5px]">
                            {can ? <button type="button" className="text-left text-accent underline decoration-dotted underline-offset-2" onClick={() => setColourBy(k)}>{k}</button> : k}
                          </dt>
                          <dd className="m-0 text-right text-[13.5px] font-semibold tabular-nums">{show(selRow[k], c)}</dd>
                        </div>
                        <p className="text-[11px] leading-snug text-muted">{c?.source}</p>
                      </div>
                    );
                  })}
                </dl>
              </section>
              {g === "identity" && (() => {
                const h = table.hotspots.find((x) => x.hotspot_id === selRow.hotspot_id)!;
                const items: [string, string][] = [
                  [s.ward, h.ward ?? "—"], [s.zone, h.zone ?? "—"], [s.landmark, h.landmark || "—"], [s.cause, h.cause || "—"],
                  [s.gps, h.source_gps || "—"],
                  [s.gpsCheck, h.gps_status === "as printed" ? s.asPrinted : `${h.gps_status === "corrected" ? s.corrected : s.approximate}: ${h.gps_note}`],
                  [s.linked(table.meta.link_m), h.linked_agrim_hotspots.join(", ") || s.none],
                ];
                return (
                  <section className="mt-3 rounded-inner bg-paper-2 px-3 py-2">
                    <h3 className="text-[12px] font-bold uppercase tracking-wide text-muted">{s.mcg}</h3>
                    <dl className="mt-1 space-y-1 text-[12.5px]">
                      {items.map(([k, v]) => (
                        <div key={k} className="grid grid-cols-[110px_minmax(0,1fr)] gap-2"><dt className="text-muted">{k}</dt><dd className="m-0">{v}</dd></div>
                      ))}
                    </dl>
                    {h.note && <p className="mt-1 text-[11.5px] text-muted">{h.note}</p>}
                  </section>
                );
              })()}
            </div>))}
          </div>
        </aside>
      )}

      {/* The whole table for this hour. */}
      {table && step && tableOpen && (
        <section aria-label={s.title} className="absolute inset-x-0 bottom-0 z-20 flex h-[40%] flex-col border-t border-rule bg-paper shadow-[0_-6px_18px_rgba(0,0,0,0.15)]">
          <div className="flex flex-wrap items-center gap-3 border-b border-rule px-4 py-2">
            <h2 className="text-[15px] font-bold">{s.title} · {fmtHour(step.hours[hour])}</h2>
            <span className="text-[12px] text-muted">{step.source}</span>
            {table.meta.skipped.length > 0 && <span className="text-[12px] text-muted">· {s.leftOut(table.meta.skipped.length)}</span>}
            <div className="ml-auto flex gap-2">
              <button type="button" className="btn btn--sm" onClick={download}>{s.download} ({s.rows(step.hours.length * table.hotspots.length)})</button>
              <button type="button" className="btn btn--sm" onClick={() => setTableOpen(false)}>{s.close}</button>
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-max min-w-full border-collapse text-[12.5px] tabular-nums">
              <thead className="sticky top-0 z-10 bg-paper-2">
                <tr>
                  {table.columns.map((c) => (
                    <th key={c.key} scope="col" title={`${c.source}. ${c.why}`}
                      className={`whitespace-nowrap border-b border-rule px-2.5 py-1.5 text-left font-mono text-[11.5px] font-semibold ${c.key === colourBy ? "bg-accent-soft text-accent" : ""}`}>
                      {NOT_COLOURABLE.has(c.key) ? c.key : <button type="button" className="font-mono hover:underline" onClick={() => setColourBy(c.key)}>{c.key}</button>}
                      {c.unit && c.unit !== "IST" && <span className="ml-1 font-sans font-normal text-muted">{c.unit}</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={String(r.hotspot_id)} onClick={() => setSelected(String(r.hotspot_id))}
                    className={`cursor-pointer border-b border-rule hover:bg-paper-2 ${r.hotspot_id === selected ? "bg-accent-soft" : ""}`}>
                    {table.columns.map((c) => (
                      <td key={c.key} className={`whitespace-nowrap px-2.5 py-1 ${typeof r[c.key] === "number" ? "text-right" : ""} ${c.key === colourBy ? "font-semibold" : ""}`}>
                        {r[c.key] === null ? <span className="text-muted">—</span> : c.key === "timestamp" ? String(r[c.key]) : String(r[c.key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
