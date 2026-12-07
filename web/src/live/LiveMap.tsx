// The Map page, on satellite imagery. Flood risk comes from one source, the MCG risk engine (engine.ts):
//   MCG's 157 waterlogging points, each coloured by the engine for the chosen window: Low (green),
//   Moderate (yellow), High (orange), Severe (red), or grey when there is no assessment
//   (live: the engine on forecast rain; simulator: a historical storm replay on recorded satellite rain)
//   residents' reports from the last 48 hours (unverified, shown, not scored)
//   your live location (only in your browser, only if you allow it)
//   a searched or clicked place, with its risk card and live weather in the right-hand panel
//   routes between two places with the engine's levels on each (from the form or Agrim Sathi)
//   the outline of Gurugram district (OpenStreetMap)
//   simulator mode: IMD's rain-gauge totals per 0.25° cell for the chosen 24 h (weather information only)
import maplibregl from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { type ImdGrid, fetchImdRain, imdCategory } from "../api";
import {
  type Level, type WindowKey, COLOR, LEVELS, SHORT, WINDOWS, byMcgId, fmtIst, label, useEngine, windowName,
} from "../engine";
import { SIM_DATE, SIM_LABEL } from "../sim";
import type { Lang } from "../i18n";
import { type McgPoint, type Post, checkRoute, fetchMcgPoints, fetchPosts } from "./api";
import PlacePanel from "./PlacePanel";
import { nameOf } from "./places";
import { type Place, setPlace, setTrip, usePlace, useTrip } from "./store";

const SAT = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SAT_CREDIT = "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community";
const COLOR_UI = { post: "#d946ef", me: "#2563eb", best: "#22c55e", risky: "#ef4444" };
const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
// Gurugram district (OpenStreetMap relation 3577685): the map opens on all of it.
const DISTRICT: [[number, number], [number, number]] = [[76.651, 28.2006], [77.2419, 28.5409]];
const INTERACTIVE = ["mcg", "posts", "me"];
// IMD's rainfall categories (24 h, mm) and the colour of each on the map.
const RAIN_STEPS: [number, string][] = [[0.1, "#bfdbfe"], [2.5, "#60a5fa"], [15.6, "#2563eb"], [64.5, "#1e3a8a"], [115.6, "#581c87"]];
const rainColor = (mm: number) => RAIN_STEPS.reduce((c, [min, col]) => (mm >= min ? col : c), "transparent");

const T = {
  en: {
    title: "Live map", sub: "Flood risk at MCG's waterlogging points, from the MCG risk engine, with residents' reports and live weather. Click any spot.",
    simTitle: "Historical storm replay", simLine: (d: string) => `${d}: the risk engine run on the satellite rain recorded then. This is a replay of a past storm, not an advance forecast.`,
    liveLine: (t: string) => `Forecast issued ${t} IST. Experimental: not yet validated against enough real flooding.`,
    loading: "Loading the risk engine's results…", failed: "The risk engine's results couldn't be loaded: every point is grey (information unavailable), which does not mean safe.",
    unavailable: "No usable forecast right now: every point is grey (information unavailable), which does not mean safe.",
    points: "MCG waterlogging points", rated: (a: number, n: number) => `${a} of ${n} points can be rated; grey = no assessment (location not verified or no data).`,
    approx: "white ring = approximate place", notProb: "Levels are relative severity, not chances of flooding.",
    posts: "Residents' reports, last 48 h (unverified)", me: "Show my live location",
    meOn: "Your live location is on", meDenied: "Location permission was refused in this browser.",
    trip: "Check a trip", from: "From", to: "To", useMe: "Use my location", go: "Show routes", busy: "Checking…",
    clear: "Clear routes", rec: "Recommended", min: "min", km: "km",
    onWay: "On the way", noneOnWay: "No MCG spot at Moderate risk or worse on the way",
    tripNa: "No risk information for this trip right now (the risk engine's results are unavailable). That does not mean the way is clear.",
    unassessed: (n: number) => `${n} listed spot${n === 1 ? "" : "s"} without an assessment`,
    reports: (n: number) => `${n} resident report${n === 1 ? "" : "s"} nearby`,
    tripNote: "Risk for the window chosen above. Times: typical road speeds (OSRM, OpenStreetMap), not live traffic; no waterlogging delay included.",
    detour: "detour", imd: "IMD rain gauges, 24 h total", imdNote: (prov: boolean) => `Weather information only. 0.25° grid (about 25 km), daily totals${prov ? ", provisional" : ""}`,
    window: "Time window",
  },
  hi: {
    title: "लाइव नक्शा", sub: "MCG की जलभराव जगहों पर जोखिम, MCG रिस्क इंजन से, लोगों की रिपोर्ट और लाइव मौसम के साथ। किसी भी जगह क्लिक करें।",
    simTitle: "तूफ़ान का ऐतिहासिक रीप्ले", simLine: (d: string) => `${d}: उस समय दर्ज सैटेलाइट बारिश पर रिस्क इंजन। यह पिछले तूफ़ान का रीप्ले है, पहले से किया गया पूर्वानुमान नहीं।`,
    liveLine: (t: string) => `पूर्वानुमान ${t} IST पर जारी। प्रायोगिक: अभी पर्याप्त असली जलभराव से जाँचा नहीं गया।`,
    loading: "रिस्क इंजन के नतीजे लोड हो रहे हैं…", failed: "रिस्क इंजन के नतीजे लोड नहीं हुए: हर जगह स्लेटी है (जानकारी उपलब्ध नहीं), इसका मतलब सुरक्षित नहीं।",
    unavailable: "अभी कोई उपयोगी पूर्वानुमान नहीं: हर जगह स्लेटी है (जानकारी उपलब्ध नहीं), इसका मतलब सुरक्षित नहीं।",
    points: "MCG जलभराव जगहें", rated: (a: number, n: number) => `${n} में से ${a} जगहों का आकलन हो सकता है; स्लेटी = आकलन नहीं (जगह जाँची नहीं गई या डेटा नहीं)।`,
    approx: "सफ़ेद घेरा = अनुमानित जगह", notProb: "स्तर तुलनात्मक गंभीरता हैं, जलभराव की संभावना नहीं।",
    posts: "लोगों की रिपोर्ट, पिछले 48 घंटे (बिना जाँची)", me: "मेरी लाइव लोकेशन दिखाएँ",
    meOn: "आपकी लाइव लोकेशन चालू है", meDenied: "इस ब्राउज़र में लोकेशन की अनुमति नहीं मिली।",
    trip: "यात्रा जाँचें", from: "कहाँ से", to: "कहाँ तक", useMe: "मेरी लोकेशन", go: "रास्ते दिखाएँ", busy: "जाँच हो रही है…",
    clear: "रास्ते हटाएँ", rec: "सुझाया गया", min: "मिनट", km: "किमी",
    onWay: "रास्ते में", noneOnWay: "रास्ते में मध्यम या ज़्यादा जोखिम वाली कोई MCG जगह नहीं",
    tripNa: "अभी इस यात्रा के जोखिम की जानकारी नहीं (रिस्क इंजन के नतीजे उपलब्ध नहीं)। इसका मतलब यह नहीं कि रास्ता साफ़ है।",
    unassessed: (n: number) => `${n} सूचीबद्ध जगह बिना आकलन`,
    reports: (n: number) => `पास में ${n} रिपोर्ट`,
    tripNote: "ऊपर चुने गए समय का जोखिम। समय: सामान्य सड़क गति (OSRM, OpenStreetMap), लाइव ट्रैफ़िक नहीं; जलभराव की देरी शामिल नहीं।",
    detour: "घुमाव", imd: "IMD रेन गेज, 24 घंटे की कुल बारिश", imdNote: (prov: boolean) => `सिर्फ़ मौसम की जानकारी। 0.25° ग्रिड (लगभग 25 किमी), दैनिक कुल${prov ? ", अस्थायी" : ""}`,
    window: "समय",
  },
};

export default function LiveMap({ lang, focus }: { lang: Lang; focus?: string | null }) {
  const s = T[lang];
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [ready, setReady] = useState(false);
  const [mcg, setMcg] = useState<McgPoint[]>([]);
  const [posts, setPosts] = useState<Post[]>([]);
  const [show, setShow] = useState({ mcg: true, posts: true, rain: true });
  const [win, setWin] = useState<WindowKey>("next_24h");
  const [imd, setImd] = useState<ImdGrid | null>(null);
  const [me, setMe] = useState<{ lat: number; lon: number; acc: number } | null>(null);
  const [meState, setMeState] = useState<"off" | "on" | "denied">("off");
  const watch = useRef<number | null>(null);
  const place = usePlace();
  const trip = useTrip();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [tripBusy, setTripBusy] = useState(false);
  const [tripErr, setTripErr] = useState<string | null>(null);

  // Data: the engine's view (live, or the simulator's replay), MCG's points, residents' reports
  // (as of the simulator's day when it is on) and, in the simulator, IMD gauge rain.
  const { view, error, sim } = useEngine();
  useEffect(() => { fetchMcgPoints().then((f) => setMcg(f.points)).catch(() => {}); }, []);
  useEffect(() => {
    let alive = true;
    setImd(null);
    if (sim) fetchImdRain(SIM_DATE).then((g) => { if (alive) setImd(g); }).catch(() => {});
    const load = () => fetchPosts(48).then((p) => { if (alive) setPosts(p); }).catch(() => {});
    load();
    const t = setInterval(load, 2 * 60_000);
    return () => { alive = false; clearInterval(t); };
  }, [sim]);

  // Live location: starts by itself only if this browser already allowed it.
  const startWatch = () => {
    if (!navigator.geolocation || watch.current !== null) return;
    watch.current = navigator.geolocation.watchPosition(
      (p) => { setMe({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy }); setMeState("on"); },
      () => { setMeState("denied"); if (watch.current !== null) navigator.geolocation.clearWatch(watch.current); watch.current = null; },
      { enableHighAccuracy: true, maximumAge: 15_000 });
  };
  useEffect(() => {
    navigator.permissions?.query({ name: "geolocation" as PermissionName }).then((r) => { if (r.state === "granted") startWatch(); }).catch(() => {});
    return () => { if (watch.current !== null) navigator.geolocation.clearWatch(watch.current); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // The map.
  useEffect(() => {
    if (!box.current) return;
    const m = new maplibregl.Map({
      container: box.current, attributionControl: false, bounds: DISTRICT,
      fitBoundsOptions: { padding: { top: 30, bottom: 30, left: 380, right: 40 } },
      style: { version: 8, glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
        sources: { sat: { type: "raster", tiles: [SAT], tileSize: 256, maxzoom: 19, attribution: SAT_CREDIT } },
        layers: [{ id: "sat", type: "raster", source: "sat" }] },
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-left");
    m.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-left");
    m.on("load", () => {
      for (const id of ["imd", "imd-pts", "routes", "flags", "mcg", "posts", "me", "place"]) m.addSource(id, { type: "geojson", data: EMPTY });
      m.addLayer({ id: "imd-fill", type: "fill", source: "imd", paint: { "fill-color": ["get", "color"], "fill-opacity": 0.42 } });
      m.addLayer({ id: "imd-line", type: "line", source: "imd", paint: { "line-color": "#e0f2fe", "line-width": 1, "line-opacity": 0.7 } });
      m.addLayer({ id: "imd-label", type: "symbol", source: "imd-pts", maxzoom: 13,
        layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Bold"], "text-size": 14, "text-allow-overlap": true },
        paint: { "text-color": "#ffffff", "text-halo-color": "#0b1f3a", "text-halo-width": 1.8 } });
      m.addSource("district", { type: "geojson", data: `${import.meta.env.BASE_URL}layers/gurugram_district.geojson` });
      m.addLayer({ id: "district-line", type: "line", source: "district",
        paint: { "line-color": "#fde68a", "line-width": 2.2, "line-opacity": 0.9, "line-dasharray": [3, 2] } });
      m.addLayer({ id: "routes-casing", type: "line", source: "routes", layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#0b1f3a", "line-width": ["case", ["==", ["get", "best"], 1], 10, 7], "line-opacity": 0.55 } });
      m.addLayer({ id: "routes-alt", type: "line", source: "routes", filter: ["==", ["get", "best"], 0],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": COLOR_UI.risky, "line-width": 4, "line-dasharray": [2, 1.5] } });
      m.addLayer({ id: "routes-best", type: "line", source: "routes", filter: ["==", ["get", "best"], 1],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": COLOR_UI.best, "line-width": 6 } });
      // MCG points: bigger the more serious, so Severe and High stand out; grey ones stay small.
      m.addLayer({ id: "mcg", type: "circle", source: "mcg", layout: { "circle-sort-key": ["get", "rank"] }, paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, ["+", 4, ["*", 1.2, ["max", ["get", "rank"], 0]]], 15, ["+", 7, ["*", 1.5, ["max", ["get", "rank"], 0]]]],
        "circle-color": ["get", "color"],
        "circle-stroke-color": ["case", ["==", ["get", "approx"], 1], "#ffffff", "#083344"],
        "circle-stroke-width": ["case", ["==", ["get", "approx"], 1], 2.5, 1.2] } });
      m.addLayer({ id: "mcg-label", type: "symbol", source: "mcg", minzoom: 13,
        layout: { "text-field": ["get", "name"], "text-font": ["Noto Sans Bold"], "text-size": 11.5, "text-offset": [0, 1.1], "text-anchor": "top", "text-optional": true },
        paint: { "text-color": "#ffffff", "text-halo-color": "#111111", "text-halo-width": 1.6 } });
      m.addLayer({ id: "posts", type: "circle", source: "posts", paint: {
        "circle-radius": 8, "circle-color": COLOR_UI.post, "circle-stroke-color": "#ffffff", "circle-stroke-width": 2.5 } });
      m.addLayer({ id: "flags", type: "circle", source: "flags", paint: {
        "circle-radius": 11, "circle-color": "transparent", "circle-stroke-color": "#fde047", "circle-stroke-width": 3 } });
      m.addLayer({ id: "me-halo", type: "circle", source: "me", paint: { "circle-radius": 18, "circle-color": COLOR_UI.me, "circle-opacity": 0.18 } });
      m.addLayer({ id: "me", type: "circle", source: "me", paint: {
        "circle-radius": 7, "circle-color": COLOR_UI.me, "circle-stroke-color": "#ffffff", "circle-stroke-width": 3 } });
      m.addLayer({ id: "place", type: "circle", source: "place", paint: {
        "circle-radius": 13, "circle-color": "transparent", "circle-stroke-color": "#ffffff", "circle-stroke-width": 4 } });
      const pick = (layer: string, toPlace: (p: Record<string, unknown>, c: [number, number]) => Place) => {
        m.on("click", layer, (e) => {
          const f = e.features?.[0];
          if (f && f.geometry.type === "Point") setPlace(toPlace(f.properties as Record<string, unknown>, f.geometry.coordinates as [number, number]));
        });
        m.on("mouseenter", layer, () => { m.getCanvas().style.cursor = "pointer"; });
        m.on("mouseleave", layer, () => { m.getCanvas().style.cursor = ""; });
      };
      pick("mcg", (p, c) => ({ name: String(p.name), label: String(p.landmark || p.name), lon: c[0], lat: c[1], kind: "mcg", ref: String(p.id) }));
      pick("posts", (p, c) => ({ name: String(p.place || "Resident report"), label: String(p.place || ""), lon: c[0], lat: c[1], kind: "community", ref: String(p.id) }));
      pick("me", (_p, c) => ({ name: lang === "hi" ? "आपकी लोकेशन" : "Your location", label: "", lon: c[0], lat: c[1], kind: "gps" }));
      // Any other spot: the risk near it and its live weather, named after the nearest place OpenStreetMap knows.
      m.on("click", (e) => {
        if (m.queryRenderedFeatures(e.point, { layers: INTERACTIVE }).length) return;
        const { lat, lng } = e.lngLat;
        const spot = lang === "hi" ? "चुनी गई जगह" : "Selected spot";
        setPlace({ name: spot, label: "", lat, lon: lng, kind: "map" });
        nameOf(lat, lng).then((n) => { if (n) setPlace({ name: n.split(",")[0], label: n, lat, lon: lng, kind: "map" }); });
      });
      setReady(true);
    });
    mapRef.current = m;
    return () => { m.remove(); mapRef.current = null; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const src = (id: string) => mapRef.current?.getSource(id) as maplibregl.GeoJSONSource | undefined;
  const fc = (features: GeoJSON.Feature[]): GeoJSON.FeatureCollection => ({ type: "FeatureCollection", features });
  const pt = (lon: number, lat: number, props: Record<string, unknown>): GeoJSON.Feature => ({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties: props });

  // Simulator: IMD gauge rain per 0.25° cell for the chosen window (windows[1] starts 08:30 on SIM_DATE).
  const imdWin = imd?.windows[win === "next_24h" ? 1 : 2];
  useEffect(() => {
    if (!ready) return;
    const h = (imd?.cell_deg ?? 0.25) / 2;
    const on = sim && show.rain && imd && imdWin;
    src("imd")?.setData(fc(on ? imd.cells.map(([la, lo], i) => {
      const mm = imdWin.mm[i];
      return { type: "Feature", properties: { color: mm === null ? "transparent" : rainColor(mm) },
        geometry: { type: "Polygon", coordinates: [[[lo - h, la - h], [lo + h, la - h], [lo + h, la + h], [lo - h, la + h], [lo - h, la - h]]] } };
    }) : []));
    // One label per cell, at its centre (a polygon label would repeat on every map tile).
    src("imd-pts")?.setData(fc(on ? imd.cells.map(([la, lo], i) => pt(lo, la, { label: imdWin.mm[i] === null ? "" : `${imdWin.mm[i]} mm` })) : []));
  }, [ready, sim, show.rain, imd, imdWin]);

  // Each map point's level in the chosen window: grey (UNAVAILABLE) until the engine answers, or if it can't.
  const rows = useMemo(() => (view ? byMcgId(view.windows[win].hotspots) : null), [view, win]);
  const levelOf = (id: string): Level => rows?.get(id)?.level ?? "UNAVAILABLE";
  const counts = useMemo(() => {
    const c: Record<Level, number> = { RED: 0, ORANGE: 0, YELLOW: 0, GREEN: 0, UNAVAILABLE: 0 };
    for (const p of mcg) c[levelOf(p.id)] += 1;
    return c;
  }, [mcg, rows]); // eslint-disable-line react-hooks/exhaustive-deps
  const rateable = useMemo(() => (view ? mcg.filter((p) => rows?.get(p.id)?.details.V != null).length : null), [view, mcg, rows]);
  useEffect(() => {
    if (ready) src("mcg")?.setData(fc(show.mcg ? mcg.map((p) => {
      const lv = levelOf(p.id);
      return pt(p.lon, p.lat, { id: p.id, name: p.name, landmark: p.landmark, approx: p.gps_status === "approximate" ? 1 : 0,
        color: COLOR[lv], rank: lv === "UNAVAILABLE" ? -1 : ["GREEN", "YELLOW", "ORANGE", "RED"].indexOf(lv) });
    }) : []));
  }, [ready, mcg, show.mcg, rows]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (ready) src("posts")?.setData(fc(show.posts ? posts.map((p) => pt(p.lon, p.lat, { id: p.id, place: p.place_name ?? "" })) : []));
  }, [ready, posts, show.posts]);
  useEffect(() => { if (ready) src("me")?.setData(fc(me ? [pt(me.lon, me.lat, {})] : [])); }, [ready, me]);
  useEffect(() => {
    if (!ready) return;
    src("place")?.setData(fc(place ? [pt(place.lon, place.lat, {})] : []));
    if (place) mapRef.current?.flyTo({ center: [place.lon, place.lat], zoom: Math.max(mapRef.current.getZoom(), 14), padding: { right: 420, left: 0, top: 0, bottom: 0 } });
  }, [ready, place]);
  useEffect(() => {
    if (!ready) return;
    src("routes")?.setData(fc((trip?.routes ?? []).slice().sort((a, b) => Number(a.recommended) - Number(b.recommended)).map((r) => ({
      type: "Feature", geometry: { type: "LineString", coordinates: r.geometry }, properties: { id: r.id, best: r.recommended ? 1 : 0 } }))));
    src("flags")?.setData(fc((trip?.routes ?? []).flatMap((r) => r.flagged.map((f) => pt(f.lon, f.lat, { name: f.name })))));
    if (trip?.routes.length) {
      const xs = trip.routes.flatMap((r) => r.geometry.map((c) => c[0])), ys = trip.routes.flatMap((r) => r.geometry.map((c) => c[1]));
      mapRef.current?.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: { top: 60, bottom: 60, left: 380, right: 80 } });
    }
  }, [ready, trip]);
  // A trip checked for another window (e.g. by Agrim Sathi) shows that window.
  useEffect(() => { if (trip?.window) setWin(trip.window); }, [trip]);

  // An MCG point picked on the home page opens its panel.
  useEffect(() => {
    if (!focus || !mcg.length) return;
    const p = mcg.find((x) => x.id === focus);
    if (p) setPlace({ name: p.name, label: p.landmark || p.name, lon: p.lon, lat: p.lat, kind: "mcg", ref: p.id });
  }, [focus, mcg]);

  const runTrip = async (useMe: boolean) => {
    setTripBusy(true); setTripErr(null);
    try {
      const t = useMe && me
        ? await checkRoute({ from_lat: me.lat, from_lon: me.lon, ...(await coordsOf(to)), window: win })
        : await checkRoute({ from, to, window: win });
      if (useMe && me) t.from.label = (await nameOf(me.lat, me.lon)) ?? t.from.label;
      setTrip(t);
    } catch (e) {
      setTripErr(e instanceof Error ? e.message : "Couldn't check the routes.");
    } finally {
      setTripBusy(false);
    }
  };
  const coordsOf = async (q: string) => {
    const { searchPlaces } = await import("./places");
    const hit = (await searchPlaces(q))[0];
    if (!hit) throw new Error(`Couldn't find "${q}" in Gurugram.`);
    return { to_lat: hit.lat, to_lon: hit.lon };
  };
  const w = view?.windows[win];
  const status = !view ? (error ? s.failed : s.loading)
    : !view.available ? (view.unavailable_reason ? `${s.unavailable} ${view.unavailable_reason}` : s.unavailable)
    : sim ? s.simLine(SIM_LABEL[lang]) : s.liveLine(fmtIst(view.issued_at!, lang));

  return (
    <div className="relative h-full w-full">
      <div className="absolute inset-0"><div ref={box} className="h-full w-full" role="application" aria-label={s.title} /></div>

      <section aria-label={s.title} className="absolute left-4 top-4 z-10 max-h-[calc(100%-170px)] w-[340px] overflow-y-auto rounded-card border border-rule bg-paper/95 p-4 shadow-lg backdrop-blur">
        <h2 className="text-[17px] font-bold text-accent">{sim ? s.simTitle : s.title}</h2>
        <p className="mt-0.5 text-[12.5px] text-ink-2">{s.sub}</p>
        <p className={`mt-2 text-[12.5px] ${sim || !view?.available ? "font-semibold text-saffron-ink" : "text-ink-2"}`}>{status}</p>
        <div role="group" aria-label={s.window} className="mt-2 flex gap-1.5">
          {WINDOWS.map((k) => (
            <button key={k} type="button" aria-pressed={win === k} onClick={() => setWin(k)}
              className={`btn btn--sm flex-1 ${win === k ? "btn--primary" : ""}`}>
              {windowName(k, sim, lang)}
            </button>
          ))}
        </div>
        {w && <p className="mt-1 text-[11.5px] text-muted">{fmtIst(w.start, lang)} → {fmtIst(w.end, lang)} IST</p>}

        <ul className="mt-3 space-y-1.5 text-[13.5px]">
          <li><label className="flex items-center gap-2">
            <input type="checkbox" className="check" checked={show.mcg} onChange={(e) => setShow({ ...show, mcg: e.target.checked })} />
            {s.points} <span className="text-muted">({mcg.length})</span></label>
            <ul aria-label={s.points} className="ml-6 mt-1 grid grid-cols-1 gap-0.5 text-[12.5px]">
              {LEVELS.map((k) => (
                <li key={k} className="flex items-center gap-2">
                  <i className="inline-block h-3 w-3 rounded-full border border-[#083344]" style={{ background: COLOR[k] }} aria-hidden />
                  <span className="flex-1">{label(k, lang)}</span>
                  <b className="tabular-nums">{mcg.length ? counts[k] : "–"}</b>
                </li>
              ))}
            </ul>
            <p className="ml-6 mt-1 text-[11.5px] text-muted">
              {rateable !== null ? `${s.rated(rateable, mcg.length)} ` : ""}{s.approx}. {s.notProb}
            </p></li>
          <li><label className="flex items-center gap-2">
            <input type="checkbox" className="check" checked={show.posts} onChange={(e) => setShow({ ...show, posts: e.target.checked })} />
            <i className="inline-block h-3 w-3 rounded-full border border-white" style={{ background: COLOR_UI.post }} aria-hidden />
            {s.posts} <span className="text-muted">({posts.length})</span></label></li>
          {sim && imd && (
            <li><label className="flex items-center gap-2">
              <input type="checkbox" className="check" checked={show.rain} onChange={(e) => setShow({ ...show, rain: e.target.checked })} />
              <i className="inline-block h-3 w-3 border border-white" style={{ background: "#2563eb" }} aria-hidden />
              {s.imd}</label>
              <p className="ml-6 text-[11.5px] text-muted">{s.imdNote(imd.provisional)}</p>
              <p className="ml-6 mt-1 flex flex-wrap gap-x-2 gap-y-0.5 text-[11px] text-ink-2">
                {RAIN_STEPS.map(([min, col]) => (
                  <span key={min} className="inline-flex items-center gap-1">
                    <i className="inline-block h-2.5 w-2.5" style={{ background: col }} aria-hidden />{imdCategory(min)[lang].replace(/ rain$| बारिश$/, "")}
                  </span>
                ))}
              </p></li>
          )}
        </ul>
        <div className="mt-3">
          {meState === "on" && me ? (
            <button type="button" className="btn btn--sm w-full" onClick={() => mapRef.current?.flyTo({ center: [me.lon, me.lat], zoom: 15 })}>
              <i className="mr-1 inline-block h-3 w-3 rounded-full border-2 border-white" style={{ background: COLOR_UI.me }} aria-hidden />{s.meOn}
            </button>
          ) : (
            <button type="button" className="btn btn--sm w-full" onClick={startWatch}>
              <i className="mr-1 inline-block h-3 w-3 rounded-full border-2 border-white" style={{ background: COLOR_UI.me }} aria-hidden />{s.me}
            </button>
          )}
          {meState === "denied" && <p className="mt-1 text-[12px] text-risk-red">{s.meDenied}</p>}
        </div>

        <div className="mt-4 border-t border-rule pt-3">
          <h3 className="text-[14px] font-bold">{s.trip}</h3>
          <form className="mt-2 space-y-2" onSubmit={(e) => { e.preventDefault(); if (from.trim() && to.trim()) runTrip(false); }}>
            <input className="field w-full text-[13.5px]" placeholder={s.from} value={from} onChange={(e) => setFrom(e.target.value)} aria-label={s.from} />
            <input className="field w-full text-[13.5px]" placeholder={s.to} value={to} onChange={(e) => setTo(e.target.value)} aria-label={s.to} />
            <div className="flex gap-2">
              <button type="submit" className="btn btn--sm btn--primary flex-1" disabled={tripBusy || !from.trim() || !to.trim()}>{tripBusy ? s.busy : s.go}</button>
              {me && <button type="button" className="btn btn--sm" disabled={tripBusy || !to.trim()} onClick={() => runTrip(true)}>{s.useMe}</button>}
            </div>
          </form>
          {tripErr && <p role="alert" className="mt-2 text-[12.5px] font-semibold text-risk-red">{tripErr}</p>}
          {trip && (
            <div className="mt-3 space-y-2">
              <p className="text-[12.5px] font-semibold">{trip.from.label} → {trip.to.label}</p>
              <p className="text-[11.5px] text-muted">{windowName(trip.window, sim, lang)}{trip.window_start ? `: ${fmtIst(trip.window_start, lang)} → ${fmtIst(trip.window_end!, lang)}` : ""}</p>
              {trip.routes.map((r) => (
                <div key={r.id} className={`rounded-inner border px-2.5 py-2 text-[12.5px] ${r.recommended ? "border-[#22c55e] bg-[#f0fdf4]" : "border-rule"}`}>
                  <div className="flex items-center gap-2">
                    <i className="inline-block h-1.5 w-5 rounded-full" style={{ background: r.recommended ? COLOR_UI.best : COLOR_UI.risky }} aria-hidden />
                    <b className="tabular-nums">{r.eta_min} {s.min}</b><span className="tabular-nums text-ink-2">· {r.distance_km} {s.km}</span>
                    {r.recommended && <span className="ml-auto rounded-full bg-[#22c55e] px-2 py-0.5 text-[11px] font-bold text-white">{s.rec}</span>}
                    {!r.recommended && r.detour && <span className="ml-auto text-[11px] text-muted">{s.detour}</span>}
                  </div>
                  <p className="mt-0.5 text-ink-2">{r.summary}</p>
                  {!trip.available ? <p className="mt-0.5 font-semibold text-saffron-ink">{s.tripNa}</p> : r.flagged.length ? (
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      <span className="font-semibold">{s.onWay}:</span>
                      {(["RED", "ORANGE", "YELLOW"] as const).filter((k) => r.counts[k]).map((k) => (
                        <span key={k} className="inline-flex items-center gap-1">
                          <i className="inline-block h-2.5 w-2.5 rounded-full border border-[#083344]" style={{ background: COLOR[k] }} aria-hidden />
                          {r.counts[k]} {SHORT[k][lang]}
                        </span>
                      ))}
                    </p>
                  ) : <p className="mt-0.5 text-risk-green">{s.noneOnWay}</p>}
                  {r.flagged.length > 0 && <p className="text-[11.5px] text-ink-2">{r.flagged.slice(0, 3).map((f) => f.name).join(" · ")}</p>}
                  {(r.unassessed.length > 0 || r.reports.length > 0) && (
                    <p className="text-[11.5px] text-muted">{[r.unassessed.length ? s.unassessed(r.unassessed.length) : "", r.reports.length ? s.reports(r.reports.length) : ""].filter(Boolean).join(" · ")}</p>
                  )}
                </div>
              ))}
              <p className="text-[11px] text-muted">{s.tripNote}</p>
              <button type="button" className="btn btn--sm w-full" onClick={() => setTrip(null)}>{s.clear}</button>
            </div>
          )}
        </div>
      </section>

      {place && <PlacePanel place={place} lang={lang} mcg={mcg} posts={posts} view={view} error={error} win={win} onWin={setWin}
        onClose={() => setPlace(null)} onPick={setPlace} />}
    </div>
  );
}
