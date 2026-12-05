"""The map's MCG points file (pipeline/mcg_points.py): every entry with a place is on it."""
import json

from pipeline import mcg_points


def test_every_placeable_entry_is_on_the_map():
    out = json.loads(mcg_points.OUT.read_text())
    m = out["meta"]
    assert m["points"] == len(out["points"]) == 157
    assert m["serials_absent_from_list"] == [121]                       # the list has no row 121
    assert {x["id"] for x in m["skipped"]} == {"MCG-078", "MCG-079"}     # no place name or GPS in the list
    assert all(p["gps_status"] in ("as printed", "corrected", "approximate") for p in out["points"])
    assert "contact" not in json.dumps(out["points"]).lower()            # no officer names or numbers
