import { describe, expect, it } from "vitest";
import { GAZETTEER, gazetteerHits, isListedAlias } from "./gazetteer";
import { indexPlaces, localPlaceHits } from "./localPlaces";
import { coordinatePlace, mcgHits, merge } from "./places";
import type { McgPoint } from "./api";

const point = (id: string, name: string, landmark = "", lat = 28.46, lon = 77.03): McgPoint => ({
  id, name, landmark, lat, lon, ward: null, zone: null, cause: "", source_gps: "", gps_status: "as printed", gps_note: "", note: "",
});

describe("place search", () => {
  it("finds places OpenStreetMap lacks, as approximate", () => {
    expect(gazetteerHits("Great Lakes Institute of Management")[0].name).toMatch(/Great Lakes/);
    expect(gazetteerHits("great la")[0].name).toMatch(/Great Lakes/);
    expect(gazetteerHits("Joyville")[0].name).toMatch(/Joyville/);
    expect(gazetteerHits("joyville gurgaon")[0].label).toMatch(/Sector 102.*approximate/);
    expect(gazetteerHits("MDI")).toHaveLength(1);
    expect(gazetteerHits("admin block")).toHaveLength(0);   // "mdi" only as a whole word
    expect(gazetteerHits("the")).toHaveLength(0);
  });

  it("every gazetteer place has a source and a spot inside Gurugram", () => {
    for (const e of GAZETTEER) {
      expect(e.source).toMatch(/^https:\/\//);
      expect(e.lat).toBeGreaterThan(28.17); expect(e.lat).toBeLessThan(28.57);
      expect(e.lon).toBeGreaterThan(76.62); expect(e.lon).toBeLessThan(77.27);
    }
  });

  it("finds MCG waterlogging points by a word of their name or landmark", () => {
    const pts = [point("a", "Subhash Chowk"), point("b", "Hero Honda Chowk", "NH-48 underpass"), point("c", "Sector 29")];
    expect(mcgHits(pts, "subhash").map((p) => p.ref)).toEqual(["a"]);
    expect(mcgHits(pts, "underpass gurgaon").map((p) => p.ref)).toEqual(["b"]);
    expect(mcgHits(pts, "ash")).toEqual([]);                // not inside a word
    expect(mcgHits(pts, "Subhash")[0].kind).toBe("mcg");
  });

  it("lists a place once", () => {
    const a = { name: "Subhash Chowk", label: "", lat: 28.4600, lon: 77.0300, kind: "mcg" as const };
    const b = { name: "subhash chowk", label: "", lat: 28.4601, lon: 77.0301, kind: "search" as const };
    const c = { name: "Subhash Chowk", label: "", lat: 28.4700, lon: 77.0300, kind: "search" as const };
    expect(merge([a], [b, c])).toEqual([a, c]);
  });

  it("ranks an exact landmark above businesses that mention it", () => {
    const index = indexPlaces([
      ["Artemis Hospital", 28.432, 77.072, "Sector 51", 0.63, ["आर्टेमिस अस्पताल"]],
      ["Pharmacy near Artemis Hospital", 28.43, 77.07, "Sector 51", 0.95],
      ["Raheja Vedaanta Tower GHI", 28.49, 76.966, "Sector 108", 0.66],
    ]);
    expect(localPlaceHits(index, "Artemis hospital Gurgaon")[0].name).toBe("Artemis Hospital");
    expect(localPlaceHits(index, "Artemis sector 51")[0].name).toBe("Artemis Hospital");
    expect(localPlaceHits(index, "आर्टेमिस अस्पताल")[0].name).toBe("Artemis Hospital");
    expect(localPlaceHits(index, "Raheja Vedanta")[0].name).toBe("Raheja Vedaanta Tower GHI");
  });

  it("normalizes sector numbers without matching a different sector", () => {
    const index = indexPlaces([
      ["Sector 10", 28.45, 76.99, "", 0.75],
      ["Sector 102", 28.47, 76.97, "", 0.95],
    ]);
    expect(localPlaceHits(index, "sec-10 Gurgaon").map((p) => p.name)).toEqual(["Sector 10"]);
    expect(localPlaceHits(index, "सेक्टर १०२").map((p) => p.name)).toEqual(["Sector 102"]);
  });

  it("ranks a hospital ahead of its sub-facilities when its name is misspelled", () => {
    const index = indexPlaces([
      ["Paras Hospital Blood Bank", 28.45, 77.083, "", 0.93],
      ["Paras Hospitals", 28.45, 77.083, "", 0.85],
    ]);
    expect(localPlaceHits(index, "Paras Hospitl")[0].name).toBe("Paras Hospitals");
    expect(localPlaceHits(index, "Paras Hospital")[0].name).toBe("Paras Hospitals");
  });

  it("accepts decimal coordinates inside the map area", () => {
    expect(coordinatePlace("28.48068, 76.97481")).toMatchObject({ lat: 28.48068, lon: 76.97481, kind: "map" });
    expect(coordinatePlace("18.5682536, 73.7207733")).toBeNull();
  });

  it("does not suggest conflicting copies of known landmarks or ignore sector qualifiers", () => {
    const known = gazetteerHits("Joyville");
    expect(isListedAlias("Joyville Gurgaon", known)).toBe(true);
    expect(isListedAlias("Shapoorji Pallonji Joyville Gurgaon", known)).toBe(true);
    expect(isListedAlias("Joyville Community Centre", known)).toBe(false);
    expect(gazetteerHits("Joyville Sector 103")).toEqual([]);
  });
});
