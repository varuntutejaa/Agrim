// Shared live-map state: the place someone searched or clicked, and the trip Agrim Sathi
// (or the map's route form) checked. Any page can set them; the Map shows them.
import { useSyncExternalStore } from "react";

export type Place = {
  name: string; label: string; lat: number; lon: number;
  kind: "search" | "gps" | "mcg" | "agrim" | "community" | "map";
  ref?: string;                      // the MCG point, Agrim hotspot or community post id
};
export type Flagged = { kind: "red" | "amber" | "mcg" | "resident"; name: string; lat: number; lon: number; detail: string; distance_m: number };
export type TripRoute = {
  id: number; summary: string; distance_km: number; eta_min: number; geometry: [number, number][];
  flagged: Flagged[]; score: number; recommended: boolean; detour?: boolean;
  counts: Record<"red" | "amber" | "resident" | "mcg", number>;
};
export type Trip = { from: { label: string; lat: number; lon: number }; to: { label: string; lat: number; lon: number };
  routes: TripRoute[]; forecast_time: string | null; note: string };

type State = { place: Place | null; trip: Trip | null };
let state: State = { place: null, trip: null };
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export const setPlace = (place: Place | null) => { state = { ...state, place }; emit(); };
export const setTrip = (trip: Trip | null) => { state = { ...state, trip }; emit(); };
const subscribe = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };
export const usePlace = () => useSyncExternalStore(subscribe, () => state.place);
export const useTrip = () => useSyncExternalStore(subscribe, () => state.trip);
