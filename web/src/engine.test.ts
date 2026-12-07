// The engine module's safety rules: unavailable or stale risk is grey, never green, and the
// labels match the engine's own (api/engine_view.py, via engineMethod.json).
import { describe, expect, it } from "vitest";

import M from "./components/about/engineMethod.json";
import { type EngineView, type Level, type Row, LABEL, LEVELS, countPoints, guard, rainText } from "./engine";

const row = (id: number, level: Level, mcg: string[], risk = 10): Row => ({
  hotspot_id: id, name: `Spot ${id}`, mcg_ids: mcg, ward: 1, zone: 1, level, onset_at: null,
  peak_at: level === "GREEN" ? null : "2026-12-07T15:00:00+05:30", rain: null, reasons: [],
  details: { risk, V: 60, tier: "Q3", profile: null, profile_text: null, top_driver: null, cause: null, flags: [] },
});

function liveView(issuedHoursAgo: number, now: number): EngineView {
  const rows = [row(1, "RED", ["MCG-001"]), row(2, "GREEN", ["MCG-002"])];
  const win = { start: "", end: "", counts: { RED: 1, ORANGE: 0, YELLOW: 0, GREEN: 1, UNAVAILABLE: 0 }, rain_max_mm: 5, hotspots: rows };
  return {
    mode: "forecast", date: "2026-12-07", issued_at: new Date(now - issuedHoursAgo * 3.6e6).toISOString(), available: true, stale: false,
    source: "test", engine_model: "test", windows: { next_24h: win, day_2: { ...win } }, hotspots_total: 2, assessable: 2,
    levels: {} as EngineView["levels"], actions: {}, vuln_floor: 0.4, formula: "", caveats: [], disclaimer: "",
  };
}

describe("guard", () => {
  const now = Date.parse("2026-12-07T12:00:00Z");

  it("keeps a fresh live forecast as it is", () => {
    const v = liveView(2, now);
    expect(guard(v, now)).toBe(v);
  });

  it("turns a live forecast older than 14 hours all grey, never green", () => {
    const g = guard(liveView(20, now), now);
    expect(g.available).toBe(false);
    for (const w of [g.windows.next_24h, g.windows.day_2]) {
      expect(w.hotspots.every((r) => r.level === "UNAVAILABLE" && r.peak_at === null)).toBe(true);
      expect(w.counts).toEqual({ GREEN: 0, YELLOW: 0, ORANGE: 0, RED: 0, UNAVAILABLE: 2 });
    }
  });

  it("leaves a replay alone however old it is", () => {
    const v = { ...liveView(5000, now), mode: "replay" as const };
    expect(guard(v, now)).toBe(v);
  });
});

describe("countPoints", () => {
  it("counts a map point with no engine row as unavailable", () => {
    const c = countPoints(["MCG-001", "MCG-002", "MCG-999"], [row(1, "ORANGE", ["MCG-001"]), row(2, "GREEN", ["MCG-002"])]);
    expect(c).toEqual({ RED: 0, ORANGE: 1, YELLOW: 0, GREEN: 1, UNAVAILABLE: 1 });
  });

  it("counts every point as unavailable when there is no result", () => {
    expect(countPoints(["MCG-001", "MCG-002"], null).UNAVAILABLE).toBe(2);
  });
});

describe("labels", () => {
  it("match the engine's own level names, in English and Hindi", () => {
    const engine = M.levels as Record<Level, { label: { en: string; hi: string } }>;
    for (const l of LEVELS) expect(LABEL[l]).toEqual(engine[l].label);
  });

  it("never describe a level as a probability or chance", () => {
    for (const l of LEVELS) expect(LABEL[l].en).not.toMatch(/probab|chance|%|confiden/i);
  });
});

describe("rainText", () => {
  it("gives the range across weather models for a forecast", () => {
    expect(rainText({ min_mm: 12, max_mm: 40, peak_1h_mm: 9, peak_hour: null, basis: "forecast", source: "" }))
      .toBe("12–40 mm in 24 h (forecast range across weather models)");
  });
  it("gives a single recorded figure for the replay", () => {
    expect(rainText({ min_mm: 31, max_mm: 31, peak_1h_mm: 9, peak_hour: null, basis: "recorded", source: "" }))
      .toBe("31 mm in 24 h (recorded)");
  });
  it("says nothing when there is no rain figure", () => {
    expect(rainText(null)).toBeNull();
  });
});
