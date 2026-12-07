// Field Report form rules and the offline queue. All inputs are SYNTHETIC test values.
import { describe, expect, it } from "vitest";
import { type FieldForm, type Spot, buildPayload, emptyForm, haversineM, istIso, nearestSpot, riskyFirst, validate } from "./logic";
import { SendError, enqueue, flush, memoryStore } from "./queue";

const HHC: Spot = { location_id: "H002", name: "Hero Honda Chowk", lat: 28.436014, lon: 77.010327, alert_level: "ORANGE" };
const SC: Spot = { location_id: "H003", name: "Subhash Chowk", lat: 28.427716, lon: 77.037107, alert_level: "RED" };
const SPOTS = [HHC, SC];
const now = new Date("2026-07-09T10:00:00+05:30");
const ok = (f: Partial<FieldForm> = {}): FieldForm => ({
  ...emptyForm(), placeMode: "suggested", locationId: "H002", water: false, drains: "no", passable: "yes", ...f,
});
const photo = { b64: "AAAA", takenAt: "2026-07-09T09:50:00+05:30", lat: null, lon: null, width: 800, height: 600 };
const ctx = (gps: { lat: number; lon: number } | null = { lat: HHC.lat, lon: HHC.lon }) =>
  ({ gps: gps ? { ...gps, accuracy: 8 } : null, spots: SPOTS, crewId: "Z3-JE-07", now });

describe("form validation", () => {
  it("accepts a complete 'no water' check without a photo", () => {
    expect(validate(ok(), ctx()).errors).toEqual([]);
  });
  it("water = yes needs depth, duration and a photo", () => {
    const e = validate(ok({ water: true }), ctx()).errors;
    expect(e).toEqual(expect.arrayContaining(["depth", "duration", "photo"]));
    expect(validate(ok({ water: true, depth: "knee", duration: "lt1h", photo }), ctx()).errors).toEqual([]);
  });
  it("needs the water answer, drains and passable", () => {
    expect(validate({ ...ok(), water: null, drains: null, passable: null }, ctx()).errors)
      .toEqual(expect.arrayContaining(["water", "drains", "passable"]));
  });
  it("rejects a name or a phone number as the crew id", () => {
    expect(validate(ok(), { ...ctx(), crewId: "Ramesh Kumar" }).errors).toContain("crew");
    expect(validate(ok(), { ...ctx(), crewId: "9876543210" }).errors).toContain("crew");
  });
  it("a new place needs a name and a pin (or GPS)", () => {
    const f = ok({ placeMode: "new", locationId: null });
    expect(validate(f, ctx(null)).errors).toEqual(expect.arrayContaining(["place", "pin"]));
    expect(validate({ ...f, newPlaceName: "New underpass", pin: { lat: 28.45, lon: 77.0 } }, ctx(null)).errors).toEqual([]);
  });
  it("warns, but doesn't block, on a photo older than 2 h", () => {
    const old = { ...photo, takenAt: "2026-07-09T06:00:00+05:30" };
    const c = validate(ok({ water: true, depth: "ankle", duration: "gt3h", photo: old }), ctx());
    expect(c.warnings).toContain("photo_old");
    expect(c.errors).toEqual([]);
  });
});

describe("GPS distance to the chosen spot", () => {
  it("measures distance correctly (about 111 m per 0.001 deg of latitude)", () => {
    expect(haversineM(28.436, 77.01, 28.437, 77.01)).toBeGreaterThan(105);
    expect(haversineM(28.436, 77.01, 28.437, 77.01)).toBeLessThan(115);
  });
  it("more than 300 m away: warning, and a reason is required", () => {
    const far = { lat: HHC.lat + 0.006, lon: HHC.lon };          // ~670 m
    const c = validate(ok(), ctx(far));
    expect(c.warnings).toContain("far");
    expect(c.errors).toContain("reason");
    expect(validate(ok({ distanceReason: "pin is across the flyover" }), ctx(far)).errors).toEqual([]);
  });
  it("within 300 m: no warning", () => {
    const c = validate(ok(), ctx({ lat: HHC.lat + 0.001, lon: HHC.lon }));
    expect(c.warnings).not.toContain("far");
    expect(c.distance).toBeLessThan(300);
  });
  it("suggests the nearest spot and lists Severe, then High, first", () => {
    expect(nearestSpot(SPOTS, SC.lat + 0.0005, SC.lon)?.spot.location_id).toBe("H003");
    expect(riskyFirst(SPOTS).map((s) => s.alert_level)).toEqual(["RED", "ORANGE"]);
  });
});

describe("payload", () => {
  it("keeps the observation time in IST and sends no depth when there's no water", () => {
    const p = buildPayload(ok(), { gps: { lat: HHC.lat, lon: HHC.lon, accuracy: 8 }, crewId: " Z3-JE-07 ", zone: "III",
      demo: true, trigger: "rain_banner", lang: "hi", observedAt: now, clientId: "test-client-0001" });
    expect(p.observed_at).toBe("2026-07-09T10:00:00+05:30");
    expect(istIso(now)).toBe("2026-07-09T10:00:00+05:30");
    expect(p.depth_class).toBeNull();
    expect(p.reporter_id).toBe("Z3-JE-07");
    expect(p.is_demo).toBe(true);
    expect(p.pin_lat).toBeNull();
  });
  it("sends the pinned spot's coordinates when the crew pins it on the satellite map", () => {
    const p = buildPayload(ok({ pin: { lat: 28.43611, lon: 77.01042 } }), { gps: { lat: HHC.lat, lon: HHC.lon, accuracy: 8 },
      crewId: "Z3-JE-07", zone: "", demo: true, trigger: "manual", lang: "en", observedAt: now, clientId: "test-client-0002" });
    expect([p.pin_lat, p.pin_lon]).toEqual([28.43611, 77.01042]);
    expect([p.lat, p.lon]).toEqual([HHC.lat, HHC.lon]);      // the phone's GPS stays separate
  });
});

describe("offline queue", () => {
  const payload = (id: string, minutesAgo: number) => buildPayload(ok(), {
    gps: null, crewId: "Z3-JE-07", zone: "", demo: true, trigger: "manual", lang: "en",
    observedAt: new Date(now.getTime() - minutesAgo * 60_000), clientId: id,
  });

  it("keeps reports while offline and sends them later with their original time", async () => {
    const store = memoryStore();
    await enqueue(store, payload("queued-a-0001", 30));
    await enqueue(store, payload("queued-b-0002", 10));
    // Still offline: nothing sent, both kept.
    const offline = await flush(store, async () => { throw new SendError(0, "no connection"); });
    expect(offline).toEqual({ sent: 0, waiting: 2, failed: 0 });
    // Back online: both sent, in order, with the times they were observed.
    const sent: string[] = [];
    const back = await flush(store, async (p) => { sent.push(String(p.observed_at)); });
    expect(back).toEqual({ sent: 2, waiting: 0, failed: 0 });
    expect(sent).toEqual(["2026-07-09T09:30:00+05:30", "2026-07-09T09:50:00+05:30"]);
  });

  it("a report the server rejects stays on the phone with the reason; server hiccups are retried", async () => {
    const store = memoryStore();
    await enqueue(store, payload("queued-c-0003", 5));
    const r1 = await flush(store, async () => { throw new SendError(503, "busy"); });
    expect(r1.waiting).toBe(1);
    const r2 = await flush(store, async () => { throw new SendError(422, "water = yes needs a photo"); });
    expect(r2).toEqual({ sent: 0, waiting: 0, failed: 1 });
    expect((await store.all())[0].error).toBe("water = yes needs a photo");
  });
});
