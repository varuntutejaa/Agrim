// A− A A+: scales the reading panels (see .text-scale in index.css), remembered in this browser.
import { useEffect, useState } from "react";

export const ZOOMS = [0.9, 1, 1.15] as const;
const ZOOM_KEY = "agrim.textZoom";

export function useTextZoom(): [number, (z: number) => void] {
  const [zoom, setZoom] = useState<number>(() => {
    try { const v = Number(localStorage.getItem(ZOOM_KEY)); return (ZOOMS as readonly number[]).includes(v) ? v : 1; } catch { return 1; }
  });
  useEffect(() => {
    document.documentElement.style.setProperty("--text-zoom", String(zoom));
    try { localStorage.setItem(ZOOM_KEY, String(zoom)); } catch { /* private mode */ }
  }, [zoom]);
  return [zoom, setZoom];
}
