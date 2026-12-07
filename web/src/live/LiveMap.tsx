// The Map page. Flood risk comes from one source, the MCG risk engine (engine.ts):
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
  type Level, type WindowKey, COLOR, LEVELS, WINDOWS, byMcgId, fmtIst, label, useEngine, windowName,
} from "../engine";
import { SIM_DATE, SIM_LABEL } from "../sim";
import type { Lang } from "../i18n";
import { type McgPoint, type Post, checkRoute, fetchMcgPoints, fetchPosts, photoSrc } from "./api";
import PlacePanel from "./PlacePanel";
import { metres, nameOf } from "./places";
import { satelliteStyle, STREET_STYLE } from "./basemap";
import RoutePlanner, { ROUTE_TEXT, RouteIcon, type RouteStops, type StopKey } from "./RoutePlanner";
import { type Place, setPlace, setTrip, usePlace, useTrip } from "./store";

const COLOR_UI = { post: "#d946ef", me: "#23729a", route: "#1b5c7a", alternative: "#6f8190" };
const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
// Gurugram district (OpenStreetMap relation 3577685): the map opens on all of it.
const DISTRICT: [[number, number], [number, number]] = [[76.651, 28.2006], [77.2419, 28.5409]];
const INTERACTIVE = ["mcg", "posts", "me"];
// IMD's rainfall categories (24 h, mm) and the colour of each on the map.
const RAIN_STEPS: [number, string][] = [[0.1, "#bfdbfe"], [2.5, "#60a5fa"], [15.6, "#2563eb"], [64.5, "#1e3a8a"], [115.6, "#581c87"]];
const rainColor = (mm: number) => RAIN_STEPS.reduce((c, [min, col]) => (mm >= min ? col : c), "transparent");
const ROUTE_LAYERS = ["routes-active", "routes-alt"];
const STOP_KEYS = ["from", "to"] as const;
type MapPanel = "route" | "layers" | null;
const emptyStops: RouteStops = { from: null, to: null };

const T = {
  en: {
    title: "Waterlogging map",
    legend: "Predicted severity", legendSim: "Predicted severity · storm replay", legendNote: "Colours by the MCG risk engine; tap a spot for what the model used.",
    simTitle: "Historical storm replay", simLine: (d: string) => `${d}: the risk engine run on the satellite rain recorded then. This is a replay of a past storm, not an advance forecast.`,
    liveLine: (t: string) => `Forecast issued ${t} IST. Experimental: not yet validated against enough real flooding.`,
    loading: "Loading the outlook…", failed: "Couldn't load the outlook. Grey points have no assessment.",
    unavailable: "Forecast unavailable. Grey points have no assessment.",
    points: "MCG waterlogging points", rated: (a: number, n: number) => `${a} of ${n} points can be rated; grey = no assessment (location not verified or no data).`,
    approx: "white ring = approximate place", notProb: "Levels are relative severity, not chances of flooding.",
    posts: "Residents' reports, last 48 h (unverified unless marked)", me: "Show my live location",
    meOn: "Your live location is on", meDenied: "Location permission was refused in this browser.",
    layers: "Map layers", directions: "Plan a drive", street: "Street map", satellite: "Satellite",
    imd: "IMD rain gauges, 24 h total", imdNote: (prov: boolean) => `Weather information only. 0.25° grid (about 25 km), daily totals${prov ? ", provisional" : ""}`,
    window: "Time window",
  },
  hi: {
    title: "जलभराव का नक्शा",
    legend: "अनुमानित गंभीरता", legendSim: "अनुमानित गंभीरता · तूफ़ान रीप्ले", legendNote: "रंग MCG रिस्क इंजन से; मॉडल ने क्या इस्तेमाल किया, देखने के लिए जगह पर टैप करें।",
    simTitle: "तूफ़ान का ऐतिहासिक रीप्ले", simLine: (d: string) => `${d}: उस समय दर्ज सैटेलाइट बारिश पर रिस्क इंजन। यह पिछले तूफ़ान का रीप्ले है, पहले से किया गया पूर्वानुमान नहीं।`,
    liveLine: (t: string) => `पूर्वानुमान ${t} IST पर जारी। प्रायोगिक: अभी पर्याप्त असली जलभराव से जाँचा नहीं गया।`,
    loading: "रिस्क इंजन के नतीजे लोड हो रहे हैं…", failed: "रिस्क इंजन के नतीजे लोड नहीं हुए: हर जगह स्लेटी है (जानकारी उपलब्ध नहीं), इसका मतलब सुरक्षित नहीं।",
    unavailable: "अभी कोई उपयोगी पूर्वानुमान नहीं: हर जगह स्लेटी है (जानकारी उपलब्ध नहीं), इसका मतलब सुरक्षित नहीं।",
    points: "MCG जलभराव जगहें", rated: (a: number, n: number) => `${n} में से ${a} जगहों का आकलन हो सकता है; स्लेटी = आकलन नहीं (जगह जाँची नहीं गई या डेटा नहीं)।`,
    approx: "सफ़ेद घेरा = अनुमानित जगह", notProb: "स्तर तुलनात्मक गंभीरता हैं, जलभराव की संभावना नहीं।",
    posts: "लोगों की रिपोर्ट, पिछले 48 घंटे (बिना जाँची, जब तक चिह्नित न हो)", me: "मेरी लाइव लोकेशन दिखाएँ",
    meOn: "आपकी लाइव लोकेशन चालू है", meDenied: "इस ब्राउज़र में लोकेशन की अनुमति नहीं मिली।",
    layers: "नक्शे की परतें", directions: "यात्रा का रास्ता", street: "सड़क नक्शा", satellite: "सैटेलाइट",
    imd: "IMD रेन गेज, 24 घंटे की कुल बारिश", imdNote: (prov: boolean) => `सिर्फ़ मौसम की जानकारी। 0.25° ग्रिड (लगभग 25 किमी), दैनिक कुल${prov ? ", अस्थायी" : ""}`,
    window: "समय",
  },
};

export default function LiveMap({ lang, focus, initialWindow, openTrip = false }: {
  lang: Lang; focus?: string | null; initialWindow?: WindowKey; openTrip?: boolean;
}) {
  const s = T[lang];
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const streetLayerIds = useRef<string[]>([]);
  const [ready, setReady] = useState(false);
  const [mcg, setMcg] = useState<McgPoint[]>([]);
  const [posts, setPosts] = useState<Post[]>([]);
  const [show, setShow] = useState({ mcg: true, posts: true, rain: true });
  const [win, setWin] = useState<WindowKey>(initialWindow ?? "next_24h");
  const [imd, setImd] = useState<ImdGrid | null>(null);
  const [me, setMe] = useState<{ lat: number; lon: number; acc: number } | null>(null);
  const [meState, setMeState] = useState<"off" | "on" | "denied">("off");
  const watch = useRef<number | null>(null);
  const place = usePlace();
  const trip = useTrip();
  const routeText = ROUTE_TEXT[lang];
  const [stops, setStops] = useState<RouteStops>(emptyStops);
  const [tripBusy, setTripBusy] = useState(false);
  const [tripErr, setTripErr] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const [panel, setPanel] = useState<MapPanel>(openTrip || trip ? "route" : null);
  const [pinTarget, setPinTarget] = useState<StopKey | null>(null);
  const [routeId, setRouteId] = useState<number | null>(null);
  const [routeExpanded, setRouteExpanded] = useState(true);
  const [streetReady, setStreetReady] = useState(false);
  const [satellite, setSatellite] = useState(true);
  const routeRequest = useRef<AbortController | null>(null);
  const locationRequest = useRef(0);
  const pinTargetRef = useRef(pinTarget);
  pinTargetRef.current = pinTarget;
  const panelRef = useRef(panel);
  panelRef.current = panel;
  const languageRef = useRef(lang);
  languageRef.current = lang;
  const selected = trip?.routes.find((route) => route.id === routeId) ?? trip?.routes.find((route) => route.recommended) ?? trip?.routes[0];

  useEffect(() => () => {
    routeRequest.current?.abort();
    locationRequest.current++;
  }, []);

  // Data: the engine's view (live, or the simulator's replay), MCG's points, residents' reports
  // (as of the simulator's day when it is on) and, in the simulator, IMD gauge rain.
  const { view, error, sim } = useEngine();
  const previousSim = useRef(sim);
  useEffect(() => {
    if (previousSim.current === sim) return;
    previousSim.current = sim;
    routeRequest.current?.abort();
    routeRequest.current = null;
    setTrip(null);
    setTripBusy(false);
    setTripErr(null);
  }, [sim]);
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
    const styleRequest = new AbortController();
    const createMap = (style: maplibregl.StyleSpecification, streets: boolean) => {
      if (!box.current || styleRequest.signal.aborted) return;
      const imagery = satelliteStyle();
      streetLayerIds.current = streets ? style.layers
        .filter((layer) => layer.type !== "background" && layer.layout?.visibility !== "none")
        .map((layer) => layer.id) : [];
      const m = new maplibregl.Map({
        container: box.current, attributionControl: false, bounds: DISTRICT,
        style: streets ? {
          ...style,
          sources: { ...style.sources, ...imagery.sources },
          layers: [...style.layers.map((layer) => streetLayerIds.current.includes(layer.id)
            ? { ...layer, layout: { ...layer.layout, visibility: "none" as const } } : layer), ...imagery.layers],
        } : style,
        fitBoundsOptions: { padding: 34 },
      });
      setStreetReady(streets);
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      m.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
      m.on("load", () => {
        for (const id of ["imd", "imd-pts", "routes", "route-access", "flags", "mcg", "posts", "me", "place"]) m.addSource(id, { type: "geojson", data: EMPTY });
        m.addLayer({ id: "imd-fill", type: "fill", source: "imd", paint: { "fill-color": ["get", "color"], "fill-opacity": 0.42 } });
        m.addLayer({ id: "imd-line", type: "line", source: "imd", paint: { "line-color": "#e0f2fe", "line-width": 1, "line-opacity": 0.7 } });
        m.addLayer({ id: "imd-label", type: "symbol", source: "imd-pts", maxzoom: 13,
          layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Bold"], "text-size": 14, "text-allow-overlap": true },
          paint: { "text-color": "#ffffff", "text-halo-color": "#0b1f3a", "text-halo-width": 1.8 } });
        m.addSource("district", { type: "geojson", data: `${import.meta.env.BASE_URL}layers/gurugram_district.geojson` });
        m.addLayer({ id: "district-line", type: "line", source: "district",
          paint: { "line-color": "#fde68a", "line-width": 2.2, "line-opacity": 0.9, "line-dasharray": [3, 2] } });
        // MCG points: bigger the more serious, so Severe and High stand out; grey ones stay small.
        m.addLayer({ id: "mcg", type: "circle", source: "mcg", layout: { "circle-sort-key": ["get", "rank"] }, paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, ["+", 4, ["*", 1.2, ["max", ["get", "rank"], 0]]], 15, ["+", 7, ["*", 1.5, ["max", ["get", "rank"], 0]]]],
          "circle-color": ["get", "color"],
          "circle-stroke-color": ["case", ["==", ["get", "approx"], 1], "#ffffff", "#15232c"],
          "circle-stroke-width": ["case", ["==", ["get", "approx"], 1], 2.5, 1.2] } });
        m.addLayer({ id: "mcg-label", type: "symbol", source: "mcg", minzoom: 13,
          layout: { "text-field": ["get", "name"], "text-font": ["Noto Sans Bold"], "text-size": 11.5, "text-offset": [0, 1.1], "text-anchor": "top", "text-optional": true },
          paint: { "text-color": "#ffffff", "text-halo-color": "#111111", "text-halo-width": 1.6 } });
        // Residents' reports are drawn as photo pins (HTML markers, below); this layer stays as their tap target.
        m.addLayer({ id: "posts", type: "circle", source: "posts", paint: {
          "circle-radius": 14, "circle-translate": [0, -26], "circle-opacity": 0, "circle-stroke-opacity": 0 } });
        m.addLayer({ id: "flags", type: "circle", source: "flags", paint: {
          "circle-radius": 11, "circle-color": "transparent", "circle-stroke-color": "#fde047", "circle-stroke-width": 3 } });
        m.addLayer({ id: "me-halo", type: "circle", source: "me", paint: { "circle-radius": 18, "circle-color": COLOR_UI.me, "circle-opacity": 0.18 } });
        m.addLayer({ id: "me", type: "circle", source: "me", paint: {
          "circle-radius": 7, "circle-color": COLOR_UI.me, "circle-stroke-color": "#ffffff", "circle-stroke-width": 3 } });
        m.addLayer({ id: "place", type: "circle", source: "place", paint: {
          "circle-radius": 13, "circle-color": "transparent", "circle-stroke-color": "#ffffff", "circle-stroke-width": 4 } });
        m.addLayer({ id: "routes-alt-casing", type: "line", source: "routes", filter: ["==", ["get", "selected"], false],
          layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#fff", "line-width": 8 } });
        m.addLayer({ id: "routes-alt", type: "line", source: "routes", filter: ["==", ["get", "selected"], false],
          layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": COLOR_UI.alternative, "line-width": 5 } });
        m.addLayer({ id: "routes-active-casing", type: "line", source: "routes", filter: ["==", ["get", "selected"], true],
          layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#fff", "line-width": 12 } });
        m.addLayer({ id: "routes-active", type: "line", source: "routes", filter: ["==", ["get", "selected"], true],
          layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": COLOR_UI.route, "line-width": 8 } });
        m.addLayer({ id: "route-access-line", type: "line", source: "route-access",
          layout: { "line-cap": "round" }, paint: { "line-color": "#754511", "line-width": 3, "line-dasharray": [1, 2] } });

        for (const layer of [...INTERACTIVE, ...ROUTE_LAYERS]) {
          m.on("mouseenter", layer, () => { if (!pinTargetRef.current) m.getCanvas().style.cursor = "pointer"; });
          m.on("mouseleave", layer, () => { if (!pinTargetRef.current) m.getCanvas().style.cursor = ""; });
        }
        m.on("click", (e) => {
          const { lat, lng } = e.lngLat;
          if (pinTargetRef.current) {
            m.jumpTo({ center: [lng, lat] });
            return;
          }
          const route = m.queryRenderedFeatures([[e.point.x - 7, e.point.y - 7], [e.point.x + 7, e.point.y + 7]], { layers: ROUTE_LAYERS })[0];
          if (route) {
            setRouteId(Number(route.properties.id));
            return;
          }
          if (panelRef.current === "route") return;
          const hit = m.queryRenderedFeatures(e.point, { layers: INTERACTIVE })[0];
          const currentLang = languageRef.current;
          if (hit?.geometry.type === "Point") {
            const [lon, lat] = hit.geometry.coordinates;
            const p = hit.properties;
            if (hit.layer.id === "mcg") setPlace({ name: p.name, label: p.landmark || "", lon, lat, kind: "mcg", ref: p.id, approximate: p.approx === 1 });
            else if (hit.layer.id === "posts") setPlace({ name: p.place || (currentLang === "hi" ? "निवासी रिपोर्ट" : "Resident report"), label: "", lon, lat, kind: "community", ref: p.id });
            else setPlace({ name: ROUTE_TEXT[currentLang].locate, label: "", lon, lat, kind: "gps" });
            return;
          }
          const pin: Place = { name: currentLang === "hi" ? "चुनी गई जगह" : "Selected spot", label: "", lat, lon: lng, kind: "map" };
          setPlace(pin);
          nameOf(lat, lng).then((result) => {
            if (!result) return;
            const [name, ...area] = result.split(", ");
            setPlace({ ...pin, name, label: area.join(", ") }, pin);
          });
        });
        setReady(true);
      });
      mapRef.current = m;
    };
    fetch(STREET_STYLE, { signal: AbortSignal.any([styleRequest.signal, AbortSignal.timeout(4500)]) })
      .then((response) => {
        if (!response.ok) throw new Error("Street map unavailable");
        return response.json() as Promise<maplibregl.StyleSpecification>;
      })
      .then((style) => createMap(style, true), () => createMap(satelliteStyle(), false));
    return () => {
      styleRequest.abort();
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, []);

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
  // Each resident report as a pink pin with a small preview of its photo.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !show.posts) return;
    const markers = posts.map((p) => {
      const name = p.place_name || (lang === "hi" ? "निवासी रिपोर्ट" : "Resident report");
      // MapLibre positions the marker by its root's transform, so the pin itself is an inner button.
      const element = document.createElement("div");
      element.className = "post-photo-pin";
      const button = document.createElement("button");
      button.type = "button";
      button.style.setProperty("--pin", COLOR_UI.post);
      button.setAttribute("aria-label", `${lang === "hi" ? "निवासी रिपोर्ट" : "Resident report"}: ${name}`);
      const img = document.createElement("img");
      img.src = photoSrc(p.photo_url);
      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      img.onerror = () => img.remove();
      button.appendChild(img);
      element.appendChild(button);
      button.addEventListener("click", (e) => {
        e.stopPropagation();
        setPlace({ name, label: "", lon: p.lon, lat: p.lat, kind: "community", ref: p.id });
      });
      return new maplibregl.Marker({ element, anchor: "bottom" }).setLngLat([p.lon, p.lat]).addTo(map);
    });
    return () => { markers.forEach((marker) => marker.remove()); };
  }, [ready, posts, show.posts, lang]);
  useEffect(() => { if (ready) src("me")?.setData(fc(me ? [pt(me.lon, me.lat, {})] : [])); }, [ready, me]);
  useEffect(() => {
    if (!ready) return;
    src("place")?.setData(fc(place ? [pt(place.lon, place.lat, {})] : []));
    const map = mapRef.current;
    if (place && map) {
      const desktop = map.getContainer().clientWidth >= 1024;
      map.flyTo({
        center: [place.lon, place.lat], zoom: Math.max(map.getZoom(), 14),
        offset: desktop ? [-30, 0] : [0, -Math.round(map.getContainer().clientHeight * 0.27)],
      });
    }
  }, [ready, place]);
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !streetReady || !map) return;
    map.setLayoutProperty("sat", "visibility", satellite ? "visible" : "none");
    for (const id of streetLayerIds.current) map.setLayoutProperty(id, "visibility", satellite ? "none" : "visible");
  }, [ready, streetReady, satellite]);

  useEffect(() => {
    if (!ready) return;
    src("routes")?.setData(fc((trip?.routes ?? []).map((route) => ({
      type: "Feature", geometry: { type: "LineString", coordinates: route.geometry },
      properties: { id: route.id, selected: route.id === selected?.id },
    }))));
    src("flags")?.setData(fc((selected?.flagged ?? []).map((flag) => pt(flag.lon, flag.lat, { name: flag.name }))));
    src("route-access")?.setData(fc(trip && selected ? STOP_KEYS.flatMap((key) => {
      const road = key === "from" ? selected.geometry[0] : selected.geometry.at(-1);
      const pin = trip[key];
      if (!road || metres(pin.lat, pin.lon, road[1], road[0]) < 10) return [];
      return [{ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[pin.lon, pin.lat], road] } }];
    }) : []));
  }, [ready, trip, selected]);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    const markers = STOP_KEYS.flatMap((key, index) => {
      const pin = trip?.[key] ?? (panel === "route" ? stops[key] : null);
      if (!pin || key === pinTarget) return [];
      const element = document.createElement("div");
      element.className = `route-map-pin ${index === 1 ? "route-map-destination" : ""}`;
      element.textContent = index === 0 ? "A" : "B";
      element.setAttribute("aria-hidden", "true");
      element.dataset.stop = key;
      return [new maplibregl.Marker({ element, anchor: "bottom" }).setLngLat([pin.lon, pin.lat]).addTo(map)];
    });
    return () => { markers.forEach((marker) => marker.remove()); };
  }, [ready, trip, panel, stops, pinTarget]);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !trip?.routes.length || panel !== "route") return;
    const bounds = new maplibregl.LngLatBounds([trip.from.lon, trip.from.lat], [trip.to.lon, trip.to.lat]);
    for (const route of trip.routes) for (const position of route.geometry) bounds.extend(position);
    const { clientWidth, clientHeight } = map.getContainer();
    const desktop = clientWidth >= 1024;
    map.fitBounds(bounds, {
      maxZoom: 16,
      padding: { top: 65, bottom: desktop ? 55 : Math.round(clientHeight * (routeExpanded ? 0.59 : 0.23)), left: desktop ? 410 : 24, right: 42 },
    });
  }, [ready, trip, panel, routeExpanded]);

  // A route sent from Sathi may have a different time window and no draft pins in this view.
  useEffect(() => {
    if (!trip) return;
    setPlace(null);
    setWin(trip.window);
    setPanel("route");
    setRouteId(null);
    setRouteExpanded(true);
    setStops((prev) => {
      const endpoint = (key: StopKey): Place => {
        const stop = trip[key];
        const picked = prev[key];
        return picked && picked.lat === stop.lat && picked.lon === stop.lon
          ? picked : { ...stop, name: stop.label, label: "", kind: "search" };
      };
      return { from: endpoint("from"), to: endpoint("to") };
    });
  }, [trip]);

  useEffect(() => {
    if (!place) return;
    routeRequest.current?.abort();
    routeRequest.current = null;
    locationRequest.current++;
    setLocating(false);
    setTripBusy(false);
    setPanel((panel) => panel === "route" ? null : panel);
    setPinTarget(null);
    if (mapRef.current) mapRef.current.getCanvas().style.cursor = "";
  }, [place]);

  // An MCG point picked on the home page opens its panel.
  useEffect(() => {
    if (!focus || !mcg.length) return;
    const p = mcg.find((x) => x.id === focus);
    if (p) setPlace({ name: p.name, label: p.landmark || p.name, lon: p.lon, lat: p.lat, kind: "mcg", ref: p.id });
    if (initialWindow) setWin(initialWindow);
  }, [focus, mcg, initialWindow]);

  const resetResult = () => {
    routeRequest.current?.abort();
    routeRequest.current = null;
    setTrip(null);
    setTripBusy(false);
    setTripErr(null);
  };
  const chooseStop = (key: StopKey, pin: Place | null) => {
    if (key === "from") {
      locationRequest.current++;
      setLocating(false);
    }
    resetResult();
    setStops((prev) => ({ ...prev, [key]: pin }));
  };
  const changeWindow = (next: WindowKey) => {
    if (next === win) return;
    resetResult();
    setWin(next);
  };
  const changePanel = (next: MapPanel) => {
    if (panel === "route" && next !== "route") {
      if (routeRequest.current) resetResult();
      locationRequest.current++;
      setLocating(false);
    }
    setPanel(next);
    if (next === "route") setPlace(null);
  };
  const startPin = (key: StopKey) => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const pin = stops[key];
    if (key === "from") {
      locationRequest.current++;
      setLocating(false);
    }
    setPlace(null);
    setPinTarget(key);
    map.getCanvas().style.cursor = "crosshair";
    map.jumpTo({
      center: pin ? [pin.lon, pin.lat] : map.getCenter(),
      zoom: pin ? Math.max(map.getZoom(), 16) : Math.max(map.getZoom(), 12),
      padding: { top: 0, bottom: 0, left: 0, right: 0 },
    });
  };
  const finishPin = (confirm: boolean) => {
    const map = mapRef.current;
    if (!map || !pinTarget) return;
    if (confirm) {
      map.stop();
      const center = map.getCenter();
      chooseStop(pinTarget, { name: routeText.dropped, label: `${center.lat.toFixed(5)}, ${center.lng.toFixed(5)}`, lat: center.lat, lon: center.lng, kind: "map" });
    } else if (trip) {
      setRouteExpanded(false);
    }
    map.getCanvas().style.cursor = "";
    setPinTarget(null);
    setPanel("route");
  };
  const locateStart = () => {
    if (!navigator.geolocation) { setTripErr(routeText.locationError); return; }
    const request = ++locationRequest.current;
    setLocating(true);
    setTripErr(null);
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      if (locationRequest.current !== request) return;
      chooseStop("from", { name: routeText.locate, label: "", lat: coords.latitude, lon: coords.longitude, kind: "gps",
        approximate: coords.accuracy > 75 });
      setMe({ lat: coords.latitude, lon: coords.longitude, acc: coords.accuracy });
      setMeState("on");
    }, () => {
      if (locationRequest.current !== request) return;
      setLocating(false);
      setTripErr(routeText.locationError);
    }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 });
  };

  const runTrip = async () => {
    const { from, to } = stops;
    if (routeRequest.current || !from || !to || locating) return;
    if (metres(from.lat, from.lon, to.lat, to.lon) < 1) { setTripErr(routeText.same); return; }
    const request = new AbortController();
    routeRequest.current = request;
    setTripBusy(true);
    setTripErr(null);
    try {
      const result = await checkRoute({ from_lat: from.lat, from_lon: from.lon, to_lat: to.lat, to_lon: to.lon, window: win }, request.signal);
      if (request.signal.aborted) return;
      result.from = { label: from.name, lat: from.lat, lon: from.lon };
      result.to = { label: to.name, lat: to.lat, lon: to.lon };
      setTrip(result);
    } catch (error) {
      if (!request.signal.aborted) setTripErr(lang === "hi" ? routeText.failed : error instanceof Error ? error.message : routeText.failed);
    } finally {
      if (routeRequest.current === request) {
        routeRequest.current = null;
        setTripBusy(false);
      }
    }
  };
  const w = view?.windows[win];
  const status = !view ? (error ? s.failed : s.loading)
    : !view.available ? s.unavailable
    : sim ? s.simLine(SIM_LABEL[lang]) : s.liveLine(fmtIst(view.issued_at!, lang));

  return (
    <div className="relative h-full w-full">
      <h1 className="sr-only">{s.title}</h1>
      <div className="absolute inset-0"><div ref={box} className="h-full w-full" role="application" aria-label={s.title} /></div>

      {!pinTarget && (
        <div className="route-surface absolute left-3 top-3 z-20 flex max-w-[calc(100%-80px)] flex-wrap items-center gap-2 lg:left-4 lg:top-4">
          <button type="button" className="btn min-h-11 rounded-full px-3.5" aria-pressed={panel === "route"}
            onClick={() => changePanel(panel === "route" ? null : "route")}><RouteIcon name="car" className="h-4 w-4" />{s.directions}</button>
          <button type="button" className="btn min-h-11 rounded-full px-3.5" aria-pressed={panel === "layers"}
            onClick={() => changePanel(panel === "layers" ? null : "layers")}>{s.layers}</button>
        </div>
      )}
      {/* Severity legend with the time window: the pins' colours, and how many spots have each. */}
      {!pinTarget && panel === null && (
        <section aria-label={sim ? s.legendSim : s.legend}
          className={`route-surface absolute bottom-8 left-3 z-10 w-[min(300px,calc(100%-24px))] rounded-[16px] border border-rule bg-paper/95 p-3 shadow-lg backdrop-blur lg:left-4 ${place ? "hidden lg:block" : ""}`}>
          <h2 className="text-[13px] font-bold text-ink">{sim ? s.legendSim : s.legend}</h2>
          <div role="group" aria-label={s.window} className="mt-2 grid grid-cols-2 gap-1.5">
            {WINDOWS.map((k) => (
              <button key={k} type="button" aria-pressed={win === k} onClick={() => changeWindow(k)}
                className={`btn btn--sm !min-h-9 !px-2 !text-[12px] ${win === k ? "btn--primary" : ""}`}>{windowName(k, sim, lang)}</button>
            ))}
          </div>
          {w && <p className="mt-1 text-[11px] text-muted">{fmtIst(w.start, lang)} → {fmtIst(w.end, lang)} IST</p>}
          <ul className="mt-2 grid grid-cols-1 gap-0.5 text-[12.5px]">
            {LEVELS.map((l) => (
              <li key={l} className="flex items-center gap-2">
                <i className="inline-block h-3 w-3 shrink-0 rounded-full border border-[#15232c]" style={{ background: COLOR[l] }} aria-hidden />
                <span className="flex-1">{label(l, lang)}</span>
                <b className="tabular-nums">{rows ? mcg.filter((p) => (rows.get(p.id)?.level ?? "UNAVAILABLE") === l).length : "–"}</b>
              </li>
            ))}
          </ul>
          <p className="mt-1.5 text-[11px] leading-snug text-muted">{s.legendNote}</p>
        </section>
      )}
      {streetReady && (
        <div className="route-surface absolute right-2.5 top-24 z-20">
          <button type="button" className="btn h-10 w-10 rounded-xl p-0" aria-label={satellite ? s.street : s.satellite}
            title={satellite ? s.street : s.satellite} onClick={() => setSatellite(!satellite)}><RouteIcon name={satellite ? "map" : "layers"} /></button>
        </div>
      )}
      {panel === "route" && <div hidden={!!pinTarget}>
        <RoutePlanner lang={lang} stops={stops} busy={tripBusy} locating={locating} error={tripErr} trip={trip} selected={selected}
          expanded={routeExpanded} sim={sim} win={win} pinReady={ready} onStop={chooseStop} onPin={startPin}
          onSwap={() => { resetResult(); setStops(({ from, to }) => ({ from: to, to: from })); }}
          onLocate={locateStart} onRun={runTrip} onEdit={resetResult} onSelect={setRouteId} onExpand={setRouteExpanded}
          onClose={() => changePanel(null)} onWindow={changeWindow} />
      </div>}
      {pinTarget && (
        <div className="route-surface route-pin-picker pointer-events-none absolute inset-0 z-30">
          <div className="route-map-pin route-pin-crosshair absolute left-1/2 top-1/2" aria-hidden>{pinTarget === "from" ? "A" : "B"}</div>
          <div className="pointer-events-auto absolute inset-x-3 bottom-3 mx-auto max-w-md rounded-[18px] border border-rule bg-paper p-4 shadow-lg">
            <h2 className="text-[17px] font-bold">{routeText.pick(routeText[pinTarget])}</h2>
            <p className="mt-1 text-[13px] text-muted">{routeText.pickHelp}</p>
            <div className="mt-3 flex justify-end gap-2">
              <button type="button" className="btn min-h-11" onClick={() => finishPin(false)}>{routeText.cancel}</button>
              <button type="button" className="btn btn--primary min-h-11" onClick={() => finishPin(true)}>{routeText.confirm}</button>
            </div>
          </div>
        </div>
      )}
      {panel === "layers" && !pinTarget && (
      <section id="map-controls" aria-label={s.layers}
        className="route-surface absolute inset-x-3 top-[68px] z-10 max-h-[calc(100%-145px)] overflow-y-auto rounded-[18px] border border-rule bg-paper p-4 shadow-lg lg:inset-x-auto lg:left-4 lg:max-h-[calc(100%-92px)] lg:w-[318px]">
        <h2 className="text-[17px] font-bold text-ink">{sim ? s.simTitle : s.title}</h2>
        <p className={`mt-2 text-[12.5px] ${sim || !view?.available ? "font-semibold text-saffron-ink" : "text-ink-2"}`}>{status}</p>
        <div role="group" aria-label={s.window} className="mt-2 flex gap-1.5">
          {WINDOWS.map((k) => (
            <button key={k} type="button" aria-pressed={win === k} onClick={() => changeWindow(k)}
              className={`btn btn--sm flex-1 ${win === k ? "btn--primary" : ""}`}>
              {windowName(k, sim, lang)}
            </button>
          ))}
        </div>
        {w && <p className="mt-1 text-[11.5px] text-muted">{fmtIst(w.start, lang)} → {fmtIst(w.end, lang)} IST</p>}

        {streetReady && <div className="mt-3 flex gap-1.5">
          <button type="button" className="btn btn--sm flex-1" aria-pressed={!satellite} onClick={() => setSatellite(false)}>{s.street}</button>
          <button type="button" className="btn btn--sm flex-1" aria-pressed={satellite} onClick={() => setSatellite(true)}>{s.satellite}</button>
        </div>}
        <ul className="mt-3 space-y-1.5 text-[13.5px]">
          <li><label className="flex items-center gap-2">
            <input type="checkbox" className="check" checked={show.mcg} onChange={(e) => setShow({ ...show, mcg: e.target.checked })} />
            {s.points} <span className="text-muted">({mcg.length})</span></label>
            <ul aria-label={s.points} className="ml-6 mt-1 grid grid-cols-1 gap-0.5 text-[12.5px]">
              {LEVELS.map((k) => (
                <li key={k} className="flex items-center gap-2">
                  <i className="inline-block h-3 w-3 rounded-full border border-[#15232c]" style={{ background: COLOR[k] }} aria-hidden />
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

      </section>)}

      {place && panel !== "route" && !pinTarget && <PlacePanel place={place} lang={lang} mcg={mcg} posts={posts} view={view} error={error} win={win} onWin={setWin}
        onClose={() => setPlace(null)} onPick={setPlace} />}
    </div>
  );
}
