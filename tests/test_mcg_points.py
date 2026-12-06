"""The map's MCG points file (pipeline/mcg_points.py): every entry with a place is on it."""
import json

from pipeline import mcg_points


def test_every_placeable_entry_is_on_the_map():
    out = json.loads(mcg_points.OUT.read_text())
    m = out["meta"]
    assert m["points"] == len(out["points"]) == 157
    assert m["serials_absent_from_list"] == [121]                       # the list has no row 121
    assert {x["id"] for x in m["skipped"]} == {"MCG-079"}                # row 79 shares row 78's merged cell
    by_id = {p["id"]: p for p in out["points"]}
    assert not any(i.startswith("MCG-X") for i in by_id)                 # merged PDF cells sit on their own rows
    assert (by_id["MCG-078"]["ward"], by_id["MCG-078"]["zone"]) == ("20", "4")
    assert by_id["MCG-078"]["source_gps"] == "28.429778333,77.14457666"
    for i in ("MCG-095", "MCG-096"):                                    # one merged GPS cell for both rows
        assert (by_id[i]["lat"], by_id[i]["lon"], by_id[i]["gps_status"]) == (28.4680992, 77.0882716, "as printed")
    assert all(p["gps_status"] in ("as printed", "corrected", "approximate") for p in out["points"])
    assert "contact" not in json.dumps(out["points"]).lower()            # no officer names or numbers
