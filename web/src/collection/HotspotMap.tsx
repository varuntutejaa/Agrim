import { useEffect, useRef } from "react";
import maplibre, { type Map as MapLibreMap } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { satelliteStyle } from "../live/basemap";
import type { Hotspot } from "./api";

export function hasCoordinates(spot: Hotspot): spot is Hotspot & { lat: number; lon: number } {
  return spot.lat != null && spot.lon != null && spot.lat >= 27.5 && spot.lat <= 29 && spot.lon >= 76 && spot.lon <= 78;
}

export default function HotspotMap({ spots, selected, onSelect }: {
  spots: Hotspot[]; selected: Hotspot | null; onSelect: (spot: Hotspot) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const select = useRef(onSelect);
  const markers = useRef(new Map<number, HTMLButtonElement>());
  select.current = onSelect;

  useEffect(() => {
    if (!box.current) return;
    const area = new maplibre.LngLatBounds();
    const instance = new maplibre.Map({
      container: box.current, style: satelliteStyle(), center: [77.035, 28.431], zoom: 11,
      attributionControl: { compact: true }, maxZoom: 19,
    });
    map.current = instance;
    instance.addControl(new maplibre.NavigationControl({ showCompass: false }), "top-right");
    const buttons = markers.current;
    const groups = new Map<string, (Hotspot & { lat: number; lon: number })[]>();
    const popup = new maplibre.Popup({ offset: 16, maxWidth: "280px" });
    for (const spot of spots.filter(hasCoordinates)) {
      const key = `${spot.lat.toFixed(5)},${spot.lon.toFixed(5)}`;
      const group = groups.get(key) ?? [];
      group.push(spot);
      groups.set(key, group);
    }
    for (const group of groups.values()) {
      const first = group[0];
      const button = document.createElement("button");
      button.type = "button";
      button.className = "grid h-7 min-w-7 cursor-pointer place-items-center rounded-full border-2 border-white bg-accent px-1 text-[10px] font-bold leading-none text-white shadow-md aria-pressed:bg-amber-600 focus-visible:outline-2 focus-visible:outline-offset-1";
      button.textContent = group.length > 1 ? String(group.length) : String(first.hotspot_id);
      button.title = group.map(x => `${x.hotspot_id} · ${x.name}`).join("\n");
      button.setAttribute("aria-label", group.length > 1 ? `${group.length} hotspots at this location` : first.name);
      button.setAttribute("aria-pressed", "false");
      button.onclick = event => {
        event.stopPropagation();
        const point = instance.project([first.lon, first.lat]);
        const choices = event.detail === 0 ? group : [...groups.values()].filter(([near]) => {
          const pixel = instance.project([near.lon, near.lat]);
          return pixel.dist(point) < 28;
        }).flat();
        if (choices.length === 1) {
          popup.remove();
          select.current(choices[0]);
          return;
        }
        const list = document.createElement("div");
        list.setAttribute("aria-label", "Nearby hotspot choices");
        list.className = "grid max-h-48 w-52 gap-1 overflow-auto p-1 text-ink";
        for (const spot of choices) {
          const item = document.createElement("button");
          item.type = "button";
          item.className = "rounded-inner px-2 py-1.5 text-left hover:bg-paper-2";
          item.textContent = `${spot.hotspot_id} · ${spot.name}`;
          item.onclick = () => { popup.remove(); select.current(spot); button.focus(); };
          list.append(item);
        }
        popup.setLngLat([first.lon, first.lat]).setDOMContent(list).addTo(instance);
        list.querySelector("button")?.focus({ preventScroll: true });
      };
      new maplibre.Marker({ element: button }).setLngLat([first.lon, first.lat]).addTo(instance);
      group.forEach(spot => buttons.set(spot.hotspot_id, button));
      area.extend([first.lon, first.lat]);
    }
    if (!area.isEmpty()) instance.fitBounds(area, { padding: 40, duration: 0, maxZoom: 13 });
    return () => { instance.remove(); buttons.clear(); map.current = null; };
  }, [spots]);

  useEffect(() => {
    const chosen = selected && markers.current.get(selected.hotspot_id);
    for (const button of new Set(markers.current.values())) button.setAttribute("aria-pressed", String(button === chosen));
    if (selected && hasCoordinates(selected)) map.current?.easeTo({ center: [selected.lon, selected.lat], zoom: 14, duration: 250 });
  }, [selected, spots]);

  return <div ref={box} aria-label="Municipal hotspot map" role="region" className="h-[330px] w-full overflow-hidden rounded-inner border border-rule bg-paper-3" />;
}
