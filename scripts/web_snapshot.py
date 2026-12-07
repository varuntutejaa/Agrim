"""Save the simulator's stored copy, so the storm replay opens instantly while the free API wakes up.

Only answers that never change are stored: the MCG risk engine's historical storm replay for the
simulator's day, and that day's IMD gauge rain for the weather panels. The live forecast is never
stored: when it can't be loaded, the site shows "Information unavailable" (grey), not an old copy.

Run it before each web deploy, against an API running the same code as the deploy. It only READS
from the API:

    python scripts/web_snapshot.py                                  # from the live API
    AGRIM_API=http://localhost:8000 python scripts/web_snapshot.py  # from a local API

Writes web/public/snapshot/*.json (served by Vercel next to the app).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "public" / "snapshot"
API = os.getenv("AGRIM_API", "https://agrim-api.onrender.com").rstrip("/")
TIMEOUT_S = 120          # a sleeping free server takes up to a minute to answer
SIM_DATE = "2026-08-23"  # web/src/sim.ts SIM_DATE

# file name -> API path (GET)
GETS = {
    "engine_sim": f"/engine/at?date={SIM_DATE}",     # the MCG risk engine's storm replay (web/src/engine.ts)
    "imd_sim": f"/rain/imd?date={SIM_DATE}",         # IMD gauge rain for the replay's weather panels
}


def call(path: str, tries: int = 4):
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(API + path, timeout=TIMEOUT_S) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == tries:
                raise
            print(f"  {path}: {e}; retrying")
            time.sleep(3 * attempt)


def save(name: str, obj) -> None:
    path = OUT / f"{name}.json"
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    print(f"  {path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Reading {API} (waking it if needed) ...")
    t0 = time.time()
    call("/health")
    print(f"  server answered after {time.time() - t0:.0f} s")
    for name, path in GETS.items():
        obj = call(path)
        if name == "engine_sim" and (obj.get("mode") != "replay" or obj.get("date") != SIM_DATE or "windows" not in obj):
            raise SystemExit(f"{path} did not answer with the engine's replay for {SIM_DATE}; is the API up to date?")
        save(name, obj)
    save("meta", {"taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "api": API, "sim_date": SIM_DATE})
    return 0


if __name__ == "__main__":
    sys.exit(main())
