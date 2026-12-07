from datetime import date

import pytest
from fastapi import HTTPException

from api import engine, risk, spot_detail

DAY = date(2026, 8, 23)


def test_replay_evidence_matches_the_mapped_spot_and_hour():
    evidence = spot_detail.explain("MCG-001", "day_2", DAY)
    row = risk.point_rows(engine.at(DAY.isoformat()), "day_2")["MCG-001"]
    assert evidence["assessment"] == row
    assert evidence["cell"]["rain_cell"] and evidence["cell"]["soil_cell"]
    assert len(evidence["vulnerability"]["components"]) == 5
    series = evidence["series"]["imerg"]
    assert len(series["hourly"]) == 24 and len(series["source_hours"]) == 191
    peak = max(series["hourly"], key=lambda h: (engine.view.RANK.get(h["warning_level"], -1), h["risk_score"] or 0))
    assert peak["warning_level"] == row["level"]
    assert round(peak["risk_score"], 1) == row["details"]["risk"]
    assert "peak_30min_rate_3h_mm_h" in peak and "rain_7d_mm" in peak


def test_unrated_point_does_not_borrow_weather_or_vulnerability():
    data = spot_detail.point_details("MCG-041b", date=DAY)
    assert data["point"]["id"] == "MCG-041b"
    assert data["assessment"]["level"] == "UNAVAILABLE"
    assert data["vulnerability"]["score"] is None and data["series"] == {}
    with pytest.raises(HTTPException) as error:
        spot_detail.point_details("MCG-000")
    assert error.value.status_code == 404
