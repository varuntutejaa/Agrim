// Pin the exact spot on a satellite map (Esri World Imagery), or a street map.
// Tap to drop the pin, drag it to adjust; the coordinates go with the report.
// MapLibre loads only when the map is opened.
import { useEffect, useRef, useState } from "react";

export type LatLon = { lat: number; lon: number };

const SATELLITE_TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_CREDIT = "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community";
const STREET_STYLE = "https://tiles.openfreemap.org/styles/positron";

function satelliteStyle() {
  return {
    version: 8 as const,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: { sat: { type: "raster" as const, tiles: [SATELLITE_TILES], tileSize: 256, maxzoom: 19, attribution: SATELLITE_CREDIT } },
    layers: [{ id: "sat", type: "raster" as const, source: "sat" }],
  };
}

type Props = {
  center: LatLon;
  pin: LatLon | null;
  onPin: (p: LatLon) => void;
  gps?: LatLon | null;
  label: string;
  satelliteLabel: string;
  streetLabel: string;
  gpsLabel: string;
  /** Fill the parent's height (a flex column) instead of a fixed height. */
  fill?: boolean;
};

export default function PinMap({ center, pin, onPin, gps, label, satelliteLabel, streetLabel, gpsLabel, fill = false }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<import("maplibre-gl").Map | null>(null);
  const markerRef = useRef<import("maplibre-gl").Marker | null>(null);
  const onPinRef = useRef(onPin);
  onPinRef.current = onPin;
  const [kind, setKind] = useState<"satellite" | "street">("satellite");

  useEffect(() => {
    let cancelled = false;
    import("maplibre-gl").then(({ default: maplibregl }) => {
      if (cancelled || !box.current) return;
      const m = new maplibregl.Map({
        container: box.current, style: kind === "satellite" ? satelliteStyle() : STREET_STYLE,
        center: [pin?.lon ?? center.lon, pin?.lat ?? center.lat], zoom: 17, maxZoom: 19, attributionControl: { compact: true },
      });
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      mapRef.current = m;
      const mk = new maplibregl.Marker({ color: "#ff9933", draggable: true });
      if (pin) mk.setLngLat([pin.lon, pin.lat]).addTo(m);
      mk.on("dragend", () => { const p = mk.getLngLat(); onPinRef.current({ lat: p.lat, lon: p.lng }); });
      markerRef.current = mk;
      // A small blue dot for where the phone is.
      if (gps) {
        const dot = document.createElement("div");
        dot.style.cssText = "width:14px;height:14px;border-radius:50%;background:#1d6fb8;border:3px solid #fff;box-shadow:0 0 0 1px #0b3d91";
        new maplibregl.Marker({ element: dot }).setLngLat([gps.lon, gps.lat]).addTo(m);
      }
      m.on("click", (e) => {
        mk.setLngLat([e.lngLat.lng, e.lngLat.lat]).addTo(m);
        onPinRef.current({ lat: e.lngLat.lat, lon: e.lngLat.lng });
      });
    });
    return () => { cancelled = true; mapRef.current?.remove(); mapRef.current = null; };
  }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className={fill ? "flex min-h-0 flex-1 flex-col" : ""}>
      <div className={fill ? "relative min-h-[200px] flex-1 short:min-h-[150px]" : "relative"}>
        {/* MapLibre's stylesheet sets position: relative on the map box, so the
            fill sizing goes on a wrapper around it. */}
        <div className={fill ? "absolute inset-0" : ""}>
          <div ref={box} role="application" aria-label={label}
            className={`${fill ? "h-full" : "h-72"} w-full overflow-hidden rounded-card border border-rule`} />
        </div>
        <div className="absolute left-2 top-2 flex gap-1" role="group" aria-label={label}>
          {(["satellite", "street"] as const).map((k) => (
            <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}
              className={`btn btn--sm shadow ${kind === k ? "btn--primary" : "bg-paper"}`}>
              {k === "satellite" ? satelliteLabel : streetLabel}
            </button>
          ))}
          {gps && (
            <button type="button" aria-label={gpsLabel} title={gpsLabel} className="btn btn--sm bg-paper shadow"
              onClick={() => mapRef.current?.flyTo({ center: [gps.lon, gps.lat], zoom: 18 })}>
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                <circle cx="12" cy="12" r="4" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
              </svg>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
