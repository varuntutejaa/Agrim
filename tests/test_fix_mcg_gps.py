"""MCG list GPS fixes (pipeline/fix_mcg_gps.py): typo fixes need evidence; printed values stay."""
import csv

from pipeline import fix_mcg_gps as fx
from pipeline import training_table as tt


def test_one_character_fixes_cover_the_common_slips():
    vals = {round(v, 7): k for v, k in fx.one_char_fixes("77.4498")}
    assert vals[77.04498] == "dropped zero"
    assert {round(v, 6) for v, _ in fx.one_char_fixes("777.029829")} >= {77.029829}      # extra character
    assert 28.5157057 in {round(v, 7) for v, _ in fx.one_char_fixes("88.5157057")}      # changed digit
    assert 77.071894 in {round(v, 6) for v, _ in fx.one_char_fixes("73.071894")}


def test_printed_gps_is_never_edited_and_every_fix_has_evidence():
    printed = {r["sr_no"]: r["gps_text"] for r in csv.DictReader(tt.HOTSPOT_LIST.open()) if r["sr_no"]}
    assert printed["5"] == "88.5157057,77.072096" and printed["152"] == "28.474647 ,777.029829"
    fixes = list(csv.DictReader(fx.OUT.open()))
    assert {r["status"] for r in fixes} <= {"corrected", "approximate", "merged", "not_found"}
    for r in fixes:
        if r["status"] in ("corrected", "approximate"):
            assert r["evidence"].strip()
            assert fx.in_area(float(r["lat"]), float(r["lon"]))
        if r["status"] == "approximate":
            assert "not the exact spot" in r["evidence"]
        if r["status"] == "corrected" and r["method"] == "one-character fix":
            assert "exactly that of" in r["evidence"] or "OpenStreetMap" in r["evidence"]


def test_entries_without_evidence_stay_off_the_map():
    fixes = {r["id"]: r for r in csv.DictReader(fx.OUT.open())}
    assert fixes["MCG-076"]["status"] == "approximate"          # Bandhwari: village centre from Wikidata (OSM has no village)
    assert "Wikidata Q4854574" in fixes["MCG-076"]["evidence"]
    assert fixes["MCG-079"]["status"] == "not_found"            # row 79 shares row 78's merged cell
    assert not {"MCG-078", "MCG-095", "MCG-096", "MCG-X2"} & set(fixes)   # GPS printed in merged cells, no fix needed
    points, skipped = tt.read_list()
    shown, bad = tt.check_points(points)
    assert {x["id"] for x in skipped + bad} == {"MCG-079"}


def test_serials_shared_by_several_lines_get_letters():
    ids = {p["id"] for p in tt.read_list()[0]}
    assert {"MCG-117a", "MCG-117b", "MCG-124a", "MCG-124b", "MCG-124c"} <= ids
