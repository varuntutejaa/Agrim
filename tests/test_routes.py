"""Route check (api/routes.py). Photon and OSRM answers here are SYNTHETIC stand-ins;
no network call is made."""
import pytest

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


def test_flags_risks_near_each_route_and_weighs_time():
    straight = {"geometry": line((77.00, 28.45), (77.04, 28.45)), "distance_km": 4.0, "eta_min": 8, "summary": "A Road"}
    around = {"geometry": line((77.00, 28.45), (77.02, 28.47), (77.04, 28.45)), "distance_km": 6.0, "eta_min": 14, "summary": "B Road"}
    pts = [{"kind": "red", "name": "Low underpass", "lat": 28.4501, "lon": 77.02, "detail": "Agrim forecast: High"},
           {"kind": "mcg", "name": "Known point", "lat": 28.4702, "lon": 77.02, "detail": "MCG list"}]
    out = routes.assess([dict(straight), dict(around)], pts)
    assert out[0]["counts"]["red"] == 1 and out[1]["counts"]["mcg"] == 1
    assert out[1]["recommended"] and not out[0]["recommended"]        # 6 min more beats driving into a Red place
    calm = routes.assess([dict(straight), dict(around)], [{**pts[1], "lat": 28.4501}])
    assert calm[0]["recommended"]                                      # one known point isn't worth 6 extra minutes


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
    trip = {"from": {"label": "Rajiv Chowk"}, "to": {"label": "Sohna Road"}, "note": "OSRM; not live traffic",
            "routes": [{"id": 1, "recommended": False, "summary": "NH48", "distance_km": 5.0, "eta_min": 9,
                        "flagged": [{"name": "Low underpass", "detail": "Agrim forecast: High", "distance_m": 40}]},
                       {"id": 2, "recommended": True, "summary": "Sohna Road", "distance_km": 6.2, "eta_min": 13, "flagged": []}]}
    sheet = "\n".join(sathi.routes_sheet(trip))
    assert "Route 1: via NH48, 5.0 km, about 9 min." in sheet and "Low underpass" in sheet
    assert "Route 2 RECOMMENDED" in sheet and "no flagged place" in sheet
    assert sathi.routes_sheet({"error": "couldn't find \"X\""}) == ['ROUTES: couldn\'t find "X"']


def test_search_covers_all_of_gurugram_district(monkeypatch):
    # Pataudi (76.75 E) and Farrukhnagar (76.83 E) were outside the old box; Mumbai never counts.
    monkeypatch.setattr(routes, "_get", lambda url, params=None, timeout=20: {"features": [
        feature("Pataudi", 76.7500, 28.3014), feature("Pataudi", 72.8, 19.0)]})
    got = routes.geocode("Pataudi")
    assert (got["lat"], got["lon"]) == (28.3014, 76.75)
