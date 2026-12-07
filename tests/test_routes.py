"""Route check (api/routes.py). Photon and OSRM answers here are SYNTHETIC stand-ins;
no network call is made."""
import pytest
import requests

from api import routes, sathi


def feature(name, lon, lat, key="place"):
    return {"geometry": {"coordinates": [lon, lat]}, "properties": {"name": name, "osm_key": key, "city": "Gurugram"}}


def test_geocode_prefers_the_place_itself(monkeypatch):
    monkeypatch.setattr(routes, "_get", lambda url, params=None, timeout=20: {"features": [
        feature("Rajiv Chowk Mosque", 77.03, 28.44, key="amenity"), feature("Rajiv Chowk", 77.033, 28.447, key="highway"),
        feature("Rajiv Chowk", 72.8, 19.0)]})                          # outside Gurugram: never chosen
    got = routes.geocode("Rajiv Chowk")
    assert got["name"] == "Rajiv Chowk" and got["lat"] == 28.447


def line(*pts):
    return [list(p) for p in pts]


def test_osrm_sends_selected_coordinates_and_limits_endpoint_snap(monkeypatch):
    def get(url, params, timeout):
        assert url.endswith("77.033025,28.447005;77.048000,28.450000;77.040000,28.450000")
        assert params["radiuses"] == "250;60;250"           # a detour point stays on its public road
        return {"code": "Ok", "routes": [{
            "geometry": {"coordinates": line((77.033, 28.447), (77.04, 28.45))},
            "distance": 800, "duration": 120, "legs": [{"summary": "Road"}],
        }]}

    monkeypatch.setattr(routes, "_get", get)
    result = routes.osrm({"lat": 28.447005, "lon": 77.033025}, {"lat": 28.45, "lon": 77.04}, via=(77.048, 28.45))
    assert result[0]["geometry"][0] == [77.033, 28.447]


def test_osrm_explains_when_a_pin_has_no_nearby_drivable_road(monkeypatch):
    def get(*args, **kwargs):
        response = requests.Response()
        response.status_code = 400
        response._content = b'{"code":"NoSegment","message":"Could not find a matching segment"}'
        response.raise_for_status()

    monkeypatch.setattr(routes, "_get", get)
    with pytest.raises(routes.RouteError, match="Adjust it to the road entrance"):
        routes.osrm({"lat": 28.45, "lon": 77.03}, {"lat": 28.45, "lon": 77.04})


def test_flags_risks_near_each_route_and_weighs_time():
    straight = {"geometry": line((77.00, 28.45), (77.04, 28.45)), "distance_km": 4.0, "eta_min": 8, "summary": "A Road"}
    around = {"geometry": line((77.00, 28.45), (77.02, 28.47), (77.04, 28.45)), "distance_km": 6.0, "eta_min": 14, "summary": "B Road"}
    high = {"kind": "engine", "level": "ORANGE", "weight": 3, "name": "Low underpass", "lat": 28.4501, "lon": 77.02,
            "detail": "MCG risk engine: High risk"}
    grey = {"kind": "unassessed", "level": "UNAVAILABLE", "weight": 0, "name": "Known point", "lat": 28.4702, "lon": 77.02,
            "detail": "On MCG's list of waterlogging points; no risk assessment available"}
    out = routes.assess([dict(straight), dict(around)], [high, grey])
    assert out[0]["counts"]["ORANGE"] == 1 and out[0]["flagged"][0]["name"] == "Low underpass"
    assert out[1]["counts"]["UNAVAILABLE"] == 1 and out[1]["unassessed"][0]["name"] == "Known point" and not out[1]["flagged"]
    assert out[1]["recommended"] and not out[0]["recommended"]        # 6 min more beats driving into a High-risk spot
    calm = routes.assess([dict(straight), dict(around)], [{**high, "level": "YELLOW", "weight": 1}])
    assert calm[0]["recommended"]                                      # one Moderate spot isn't worth 6 extra minutes
    unknown = routes.assess([dict(straight), dict(around)], [{**grey, "lat": 28.4501}])
    assert unknown[0]["recommended"] and unknown[0]["score"] == 0     # no assessment is listed, never scored as risk


def test_a_resident_report_counts_against_a_route_and_brings_detours(monkeypatch):
    straight = {"geometry": line((77.00, 28.45), (77.04, 28.45)), "distance_km": 4.0, "eta_min": 8, "summary": "A Road"}
    around = {"geometry": line((77.00, 28.45), (77.02, 28.47), (77.04, 28.45)), "distance_km": 6.0, "eta_min": 14, "summary": "B Road"}
    post = {"id": "p1", "place_name": "Test chowk", "lat": 28.4501, "lon": 77.02, "created_at": "2026-08-24T08:00:00+00:00",
            "note": "SYNTHETIC test: knee-deep water"}
    out = routes.assess([dict(straight), dict(around)], [], routes.report_points([post]))
    assert out[0]["reports"][0]["name"] == "Test chowk" and out[0]["score"] == 3
    assert out[1]["recommended"] and not out[0]["recommended"]        # 6 min more beats driving into a reported flood
    verified = routes.report_points([{**post, "verified": True}])[0]
    assert verified["weight"] == 5 and "verified by MCG staff" in verified["detail"]
    # Only one way by road, past the report: real detours around it are looked for.
    calls = []
    monkeypatch.setattr(routes, "osrm", lambda a, b, via=None, alternatives=True: calls.append(via) or
                        [{**around, "eta_min": 12} if via else dict(straight)])   # within DETOUR_MAX of 8 min
    view_ = {"windows": {"next_24h": {"start": None, "end": None, "hotspots": []}}, "available": True, "mode": "forecast"}
    monkeypatch.setattr(routes, "risk_points", lambda v, w="next_24h": [])
    monkeypatch.setattr(routes, "snap_public", lambda lon, lat: (lon, lat))    # synthetic roads: every point is public
    monkeypatch.setattr(routes, "off_public_m", lambda r, step=20: 0)
    res = routes.check({"lat": 28.45, "lon": 77.00}, {"lat": 28.45, "lon": 77.04}, view_, [post])
    assert any(calls), "a detour was requested"
    assert len(res["routes"]) == 2 and next(r for r in res["routes"] if r["recommended"])["summary"] == "B Road"


def test_alternatives_keep_to_public_roads(tmp_path, monkeypatch):
    import json
    # One SYNTHETIC public road along 28.45 N; a route that leaves it mid-trip (a society's lanes) is refused.
    road = {"type": "Feature", "properties": {"highway": "primary"}, "geometry": {"type": "LineString",
            "coordinates": [[76.99, 28.45], [77.05, 28.45]]}}
    path = tmp_path / "public_roads.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [road]}))
    monkeypatch.setattr(routes, "PUBLIC_ROADS", path)
    routes._public.cache_clear()
    try:
        along = {"geometry": line((77.00, 28.45), (77.04, 28.45))}
        through = {"geometry": line((77.00, 28.45), (77.015, 28.45), (77.02, 28.46), (77.025, 28.45), (77.04, 28.45))}
        assert routes.off_public_m(along) == 0
        assert routes.off_public_m(through) > routes.OFF_PUBLIC_MAX_M
        lon, lat = routes.snap_public(77.02, 28.455)                   # a detour point moves onto the road
        assert abs(lat - 28.45) < 1e-4 and abs(lon - 77.02) < 1e-3
        assert routes.snap_public(77.02, 28.60) is None                 # no public road within reach
    finally:
        routes._public.cache_clear()


def test_missing_place_is_a_plain_error(monkeypatch):
    monkeypatch.setattr(routes, "geocode", lambda q: None if q == "Nowhere Nagar" else {"name": q, "label": q, "lat": 28.45, "lon": 77.0})
    with pytest.raises(routes.RouteError, match="Nowhere Nagar"):
        routes.check_places("Nowhere Nagar", "Sohna Road")


def test_trip_questions_are_recognised():
    assert sathi.find_trip("What complications are there from Rajiv Chowk to Sohna Road?") == ("Rajiv Chowk", "Sohna Road")
    assert sathi.find_trip("route between Hero Honda Chowk and Cyber Hub today") == ("Hero Honda Chowk", "Cyber Hub")
    assert sathi.find_trip("मुझे राजीव चौक से सोहना रोड तक जाना है") == ("राजीव चौक", "सोहना रोड")
    assert sathi.find_trip("Which roads should I avoid today?") is None


def test_routes_go_on_the_data_sheet_with_times_and_flags():
    trip = {"from": {"label": "Rajiv Chowk"}, "to": {"label": "Sohna Road"}, "note": "OSRM; not live traffic", "window": "day_2",
            "routes": [{"id": 1, "recommended": False, "summary": "NH48", "distance_km": 5.0, "eta_min": 9,
                        "flagged": [{"name": "Low underpass", "detail": "MCG risk engine: High risk", "distance_m": 40}],
                        "unassessed": [{"name": "Known point"}]},
                       {"id": 2, "recommended": True, "summary": "Sohna Road", "distance_km": 6.2, "eta_min": 13, "flagged": []}]}
    sheet = "\n".join(sathi.routes_sheet(trip))
    assert sheet.startswith("ROUTES from Rajiv Chowk to Sohna Road, risk for THE 24 H AFTER (24-48 h)")
    assert "Route 1: via NH48, 5.0 km, about 9 min." in sheet and "Low underpass (MCG risk engine: High risk, 40 m" in sheet
    assert "also on it: 1 MCG spot(s) with no assessment" in sheet
    assert "Route 2 RECOMMENDED" in sheet and "no spot the engine rates Moderate or worse" in sheet
    assert sathi.routes_sheet({"error": "couldn't find \"X\""}) == ['ROUTES: couldn\'t find "X"']


def test_a_route_check_with_no_assessment_says_so(monkeypatch):
    """When the engine can't answer, the trip says the risk is unavailable: nothing is shown as clear."""
    from api import risk
    grey = risk._empty(None, "No forecast newer than 14 h could be loaded.")
    monkeypatch.setattr(routes, "osrm", lambda a, b, via=None, alternatives=True: [
        {"geometry": line((77.10, 28.488), (77.11, 28.489)), "distance_km": 1.0, "eta_min": 3, "summary": "A Road"}])
    out = routes.check({"lat": 28.488, "lon": 77.10}, {"lat": 28.489, "lon": 77.11}, grey, [])
    assert out["available"] is False and out["window"] == "next_24h"
    assert all(p["level"] == "UNAVAILABLE" and p["weight"] == 0 for r in out["routes"] for p in r["unassessed"])
    assert all(r["score"] == 0 and not r["flagged"] for r in out["routes"])


def test_search_covers_all_of_gurugram_district(monkeypatch):
    # Pataudi (76.75 E) and Farrukhnagar (76.83 E) were outside the old box; Mumbai never counts.
    monkeypatch.setattr(routes, "_get", lambda url, params=None, timeout=20: {"features": [
        feature("Pataudi", 76.7500, 28.3014), feature("Pataudi", 72.8, 19.0)]})
    got = routes.geocode("Pataudi")
    assert (got["lat"], got["lon"]) == (28.3014, 76.75)
