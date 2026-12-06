#!/usr/bin/env bash
# Rebuild the IMERG branch from raw Earth Engine exports (run from anywhere).
# Usage: bash src/pipeline/run_imerg_pipeline.sh <folder with the 20 imerg_halfhourly_*.csv files>
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
IN="${1:?folder with imerg_halfhourly_*.csv}"
python3 "$HERE/imerg_preprocess.py" --imerg-dir "$IN" --out-dir "$ROOT/data/weather/imerg"
python3 "$HERE/rainfall_hazard_model_imerg.py" --features "$ROOT/data/weather/imerg/imerg_features_unit.csv" --out-dir "$ROOT/results/hazard_imerg"
python3 "$HERE/risk_engine.py" --hazard "$ROOT/results/hazard_imerg/hazard_scores_unit.csv" --mapping "$ROOT/data/mappings/weather_unit_mapping.csv" --out-dir "$ROOT/results/risk_imerg"
python3 "$HERE/compare_risk_models.py"
