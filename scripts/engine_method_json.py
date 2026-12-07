"""Write web/src/components/about/engineMethod.json: the engine settings the "How risk is worked out" page shows.

Everything is copied from flood_ml_engine/config (the engine's own settings) and api/engine_view.py (the level
names and travel advice the whole site uses), so the page can't drift from the engine.
tests/test_consistency.py fails if the file is out of date.

  python scripts/engine_method_json.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "flood_ml_engine" / "config"
OUT = ROOT / "web" / "src" / "components" / "about" / "engineMethod.json"


def build() -> dict:
    from api import engine_view as view

    risk = json.loads((CONFIG / "risk_engine_config.json").read_text())
    imerg = json.loads((CONFIG / "hazard_model_imerg_config.json").read_text())
    vul = json.loads((CONFIG / "static_vulnerability_config.json").read_text())
    return {
        "formula": risk["formula"],
        "vuln_floor": risk["vuln_floor"],
        "hazard_weights": imerg["rain_weights"],
        "wetness_floor": imerg["wetness_floor"],
        "hazard_bands": risk["hazard_bands"],
        "tier_thresholds": risk["vulnerability_tier_thresholds"],
        "tier_basis": risk["vulnerability_tier_basis"],
        "matrix": risk["warning_matrix"],
        "actions": risk["operational_actions"],
        "levels": {k: {"label": view.LABEL[k], "advice": view.ADVICE[k]} for k in view.ALL_LEVELS},
        "vulnerability_weights": vul["effective_weights"],
        "train_years": imerg["train_years"],
        "test_year": imerg["test_year"],
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
