"""X (Twitter): OPTIONAL, official API v2 recent search only. Never scraped.

Runs only if X_BEARER_TOKEN is in .env; otherwise logs "skipped: no token".
Recent search covers the last 7 days, so this only helps live mode.

Privacy: only the post URL (https://x.com/i/web/status/<id>), text and date are
kept. Never the author's handle, name or profile link.
"""
import os
from datetime import date

import requests

from pipeline.config import USER_AGENT

API = "https://api.x.com/2/tweets/search/recent"
QUERY = "(Gurugram OR Gurgaon) (waterlogging OR waterlogged OR flooded OR underpass OR जलभराव) -is:retweet"


def collect(start: date, end: date, log=print) -> list[dict]:
    token = os.getenv("X_BEARER_TOKEN")
    if not token:
        log("  x_api: skipped: no token")
        return []
    r = requests.get(API, params={"query": QUERY, "max_results": 100, "tweet.fields": "created_at,lang"},
                     headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}, timeout=30)
    if r.status_code != 200:
        log(f"  x_api: HTTP {r.status_code}; skipped")
        return []
    items = []
    for t in r.json().get("data", []):
        d = t["created_at"][:10]
        if not (start.isoformat() <= d <= end.isoformat()):
            continue
        items.append({"url": f"https://x.com/i/web/status/{t['id']}", "title": t["text"][:120], "outlet": "x.com",
                      "published_at": d, "text_or_snippet": t["text"], "source": "x", "lang": t.get("lang", "")})
    return items
