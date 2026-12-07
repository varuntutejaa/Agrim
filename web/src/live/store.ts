// Shared live-map state: the place someone searched or clicked, and the trip Agrim Sathi
// (or the map's route form) checked. Any page can set them; the Map shows them.
import { useSyncExternalStore } from "react";
import type { Level, WindowKey } from "../engine";

export type Place = {
  name: string; label: string; lat: number; lon: number;
  kind: "search" | "gps" | "mcg" | "community" | "map";
  ref?: string;                      // the MCG point or community post id
  approximate?: boolean;
  source?: "osm" | "overture";
};
/** A place near a route: an MCG point the engine rates Moderate or worse ("engine"), one it can't assess
 *  ("unassessed", listed only), or a resident report (counts against the route, like a High-risk spot). */
export type NearPoint = {
  kind: "engine" | "unassessed" | "resident"; level?: Level; weight?: number; id?: string; verified?: boolean;
  name: string; lat: number; lon: number; detail: string; distance_m: number;
};
export type TripRoute = {
  id: number; summary: string; distance_km: number; eta_min: number; geometry: [number, number][];
  flagged: NearPoint[]; unassessed: NearPoint[]; reports: NearPoint[]; score: number; recommended: boolean; detour?: boolean;
  counts: Record<"RED" | "ORANGE" | "YELLOW" | "UNAVAILABLE", number>;
};
export type Trip = {
  from: { label: string; lat: number; lon: number }; to: { label: string; lat: number; lon: number };
  routes: TripRoute[]; window: WindowKey; window_start: string | null; window_end: string | null;
  mode: "forecast" | "replay" | null; available: boolean; forecast_time: string | null; note: string;
};

type State = { place: Place | null; trip: Trip | null };
let state: State = { place: null, trip: null };
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export const setPlace = (place: Place | null, onlyIfCurrent?: Place) => {
  if (onlyIfCurrent && state.place !== onlyIfCurrent) return;
  state = { ...state, place };
  emit();
};
export const setTrip = (trip: Trip | null) => { state = { ...state, trip }; emit(); };
const subscribe = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };
export const usePlace = () => useSyncExternalStore(subscribe, () => state.place);
export const useTrip = () => useSyncExternalStore(subscribe, () => state.trip);
