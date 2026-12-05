// A small map for dropping a pin on a new place. Loads MapLibre only when opened.
import { useEffect, useRef } from "react";

export default function PinMap({ center, pin, onPin, label }:
  { center: { lat: number; lon: number }; pin: { lat: number; lon: number } | null; onPin: (p: { lat: number; lon: number }) => void; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const marker = useRef<{ setLngLat: (x: [number, number]) => unknown } | null>(null);
  const onPinRef = useRef(onPin);
  onPinRef.current = onPin;
  useEffect(() => {
    let map: { remove: () => void } | null = null;
    let cancelled = false;
    import("maplibre-gl").then(({ default: maplibregl }) => {
      if (cancelled || !box.current) return;
      const m = new maplibregl.Map({ container: box.current, style: "https://tiles.openfreemap.org/styles/positron",
        center: [center.lon, center.lat], zoom: 15, attributionControl: { compact: true } });
      map = m;
      const mk = new maplibregl.Marker({ color: "#0b3d91" });
      if (pin) mk.setLngLat([pin.lon, pin.lat]).addTo(m);
      marker.current = mk;
      m.on("click", (e) => {
        mk.setLngLat([e.lngLat.lng, e.lngLat.lat]).addTo(m);
        onPinRef.current({ lat: e.lngLat.lat, lon: e.lngLat.lng });
      });
    });
    return () => { cancelled = true; map?.remove(); };
  }, [center.lat, center.lon]); // eslint-disable-line react-hooks/exhaustive-deps
  return <div ref={box} role="application" aria-label={label} className="h-56 w-full overflow-hidden rounded-card border border-rule" />;
}
