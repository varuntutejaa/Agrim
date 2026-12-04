"""GMDA OneMap (ArcGIS REST): catalogue, natural flow direction, watersheds, waterlogging surveys.

Run from the repo root:
    python -m pipeline.fetch_gmda

What it does
  1. Lists every folder and service on the server and saves the catalogue.
  2. Downloads, page by page (f=geojson, all fields), every layer whose name
     matches flood_survey_2 / natural flow direction / watershed.
  3. Inspects Harsac_waterlog and Flood_survey_v2: downloads any layer with
     records and reports field names and counts; empty layers are reported empty.

Writes data/external/gmda/ (catalogue.json, <service>__<layer>.geojson, summary.json).
That folder is gitignored: GMDA's licence for reuse isn't stated, so raw files
are not redistributed; only derived numbers, with attribution, go into the repo.
If the server can't be reached, the failure is recorded in provenance.json.
"""
import json
import re
import time

import requests

from pipeline.config import DATA_DIR
from pipeline.provenance import GENERIC_UA, failed, record

ROOT_URL = "https://onemapdepts.gmda.gov.in/server/rest/services"
OUT = DATA_DIR / "external" / "gmda"
WANT = re.compile(r"flood_survey_2|natural.?flow|flow.?direction|watershed", re.I)
INSPECT = re.compile(r"harsac_waterlog|flood_survey_v2", re.I)
PAGE = 1000


def get(s, url, **params):
    for attempt in range(3):
        try:
            r = s.get(url, params={"f": "json", **params}, timeout=60)
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


# Named in the brief. Used when the server refuses to list its catalogue (it
# answers 403 on the root), since individual services can still be public.
KNOWN = [{"name": n, "type": t} for n in ("flood_survey_2", "Harsac_waterlog", "Flood_survey_v2")
         for t in ("MapServer", "FeatureServer")]


def catalogue(s) -> tuple[list[dict], str]:
    services, folders = [], [""]
    try:
        while folders:
            f = folders.pop()
            d = get(s, f"{ROOT_URL}/{f}" if f else ROOT_URL)
            folders += [x for x in d.get("folders", [])]
            services += d.get("services", [])
        return services, "full catalogue listed"
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 403:
            return KNOWN, "catalogue listing refused (HTTP 403); checked the services named in the brief only"
        raise


def download(s, url: str) -> tuple[dict, int]:
    feats, offset = [], 0
    while True:
        r = s.get(f"{url}/query", params={"where": "1=1", "outFields": "*", "f": "geojson", "resultOffset": offset,
                                          "resultRecordCount": PAGE, "returnGeometry": "true"}, timeout=120)
        r.raise_for_status()
        page = r.json().get("features", [])
        feats += page
        if len(page) < PAGE:
            break
        offset += PAGE
    return {"type": "FeatureCollection", "features": feats}, len(feats)


class LegacyTLS(requests.adapters.HTTPAdapter):
    """GMDA's server only offers an old TLS handshake (legacy renegotiation) that
    OpenSSL 3 refuses by default. Allowed for this one public, read-only server:
    nothing secret is sent, so the weaker handshake risks nothing here."""

    def init_poolmanager(self, *args, **kwargs):
        import ssl
        ctx = ssl.create_default_context()
        ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
        kwargs["ssl_context"] = ctx
        return super().init_poolmanager(*args, **kwargs)


def main():
    s = requests.Session()
    s.headers["User-Agent"] = GENERIC_UA
    s.mount("https://onemapdepts.gmda.gov.in/", LegacyTLS())
    try:
        services, how = catalogue(s)
    except Exception as e:  # noqa: BLE001
        failed("gmda_onemap", url=ROOT_URL, reason=f"{type(e).__name__}: {e}")
        raise SystemExit(f"GMDA OneMap not reachable: {e}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "catalogue.json").write_text(json.dumps({"how": how, "services": services}, indent=1))
    summary = []
    done = set()
    for sv in services:
        base = f"{ROOT_URL}/{sv['name']}/{sv['type']}"
        try:
            d = get(s, base)
        except Exception as e:  # noqa: BLE001
            summary.append({"service": f"{sv['name']} ({sv['type']})", "error": str(e)})
            continue
        if "error" in d:
            summary.append({"service": f"{sv['name']} ({sv['type']})", "error": d["error"].get("message", "error")})
            continue
        if sv["name"] in done:          # same layers as the MapServer already fetched
            continue
        done.add(sv["name"])
        layers = d.get("layers", [])
        if INSPECT.search(sv["name"]) or WANT.search(sv["name"]):
            layers = layers   # every layer of a named service is checked
        for ly in layers:
            label = f"{sv['name']} / {ly['name']}"
            if not (WANT.search(label) or INSPECT.search(label)):
                summary.append({"layer": label, "note": "not requested; skipped"})
                continue
            url = f"{base}/{ly['id']}"
            try:
                info = get(s, url)
                count = get(s, f"{url}/query", where="1=1", returnCountOnly="true").get("count", 0)
                entry = {"layer": label, "url": url, "count": count,
                         "fields": [f["name"] for f in info.get("fields", [])]}
                if count:
                    fc, n = download(s, url)
                    name = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_") + ".geojson"
                    (OUT / name).write_text(json.dumps(fc))
                    entry["file"] = name
                    entry["downloaded"] = n
                else:
                    entry["note"] = "empty layer"
                summary.append(entry)
            except Exception as e:  # noqa: BLE001
                summary.append({"layer": label, "url": url, "error": str(e)})
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    record("gmda_onemap", url=ROOT_URL, licence="Not stated by GMDA; raw files kept out of the repository",
           attribution="Gurugram Metropolitan Development Authority (GMDA) OneMap",
           outputs=["data/external/gmda/ (gitignored)"],
           counts={"services_tried": len(services), "layers_checked": sum(1 for x in summary if "count" in x),
                   "layers_with_records": sum(1 for x in summary if x.get("count")),
                   "features_downloaded": sum(x.get("downloaded", 0) for x in summary)},
           notes=how + ". The server needs a legacy TLS handshake, allowed for this host only.")
    print(json.dumps(summary, indent=1)[:3000])


if __name__ == "__main__":
    main()
