"""GDELT DOC 2.0 API: news articles about waterlogging in Gurugram (free, no key).

https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
GDELT asks for at most one request every 5 seconds; this waits 6.
Returns article metadata only (title, URL, outlet, date); the text is fetched
separately by fetch_article.py, which respects each site's robots.txt.
"""
import time
from datetime import date, datetime

import requests

from pipeline.config import USER_AGENT
from pipeline.reports.sources.common import ENGLISH_TERMS, HINDI_TERMS, PLACES_EN, PLACES_HI, outlet_of

API = "https://api.gdeltproject.org/api/v2/doc/doc"
WAIT_S = 6
_last = {"t": 0.0}


def queries() -> list[tuple[str, str]]:
    en = f"({' OR '.join(PLACES_EN)}) ({' OR '.join(ENGLISH_TERMS)})"
    hi = f"({' OR '.join(PLACES_HI)}) ({' OR '.join(HINDI_TERMS)})"
    return [("en", en), ("hi", hi)]


def _get(params: dict) -> dict | None:
    for attempt in range(3):
        wait = WAIT_S - (time.monotonic() - _last["t"])
        if wait > 0:
            time.sleep(wait)
        _last["t"] = time.monotonic()
        try:
            r = requests.get(API, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
        except requests.RequestException:
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 200 and r.text.lstrip().startswith("{"):
            return r.json()
        if r.status_code == 200 and not r.text.strip():
            return {"articles": []}             # no results
        time.sleep(15 * (attempt + 1))          # rate-limit text or server error: back off
    return None


def collect(start: date, end: date, log=print) -> list[dict]:
    items = []
    for lang, q in queries():
        data = _get({"query": q, "mode": "artlist", "format": "json", "maxrecords": 250, "sort": "datedesc",
                     "startdatetime": start.strftime("%Y%m%d000000"), "enddatetime": end.strftime("%Y%m%d235959")})
        if data is None:
            log(f"  gdelt {lang} {start}..{end}: failed after retries")
            continue
        arts = data.get("articles", [])
        if len(arts) >= 250:
            log(f"  gdelt {lang} {start}..{end}: 250 results (the cap); a shorter window would find more")
        for a in arts:
            seen = a.get("seendate", "")
            try:
                published = datetime.strptime(seen, "%Y%m%dT%H%M%SZ").date().isoformat()
            except ValueError:
                published = ""
            items.append({"url": a["url"], "title": a.get("title", ""), "outlet": a.get("domain") or outlet_of(a["url"]),
                          "published_at": published, "text_or_snippet": "", "source": "gdelt",
                          "lang": a.get("language", lang)})
    return items
