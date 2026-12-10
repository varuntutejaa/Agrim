"""Fetch an article's text, politely, and cache it for re-runs.

- robots.txt is checked for every site (our USER_AGENT); disallowed pages are skipped.
- At most one request per second per site; 20 s timeouts; two retries.
- Text is extracted with trafilatura and cached in data/cache/reports/articles/
  (gitignored: full text is never committed or served).
"""
import hashlib
import json
import time
import urllib.robotparser
from urllib.parse import urlsplit

import requests

from pipeline.config import CACHE_DIR, USER_AGENT

ARTICLE_CACHE = CACHE_DIR / "reports" / "articles"
PER_SITE_S = 1.0
_last: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def _key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()


def cached(url: str) -> dict | None:
    p = ARTICLE_CACHE / f"{_key(url)}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _polite(host: str):
    wait = PER_SITE_S - (time.monotonic() - _last.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.monotonic()


def allowed(url: str) -> bool:
    p = urlsplit(url)
    host = p.netloc
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            _polite(host)
            r = requests.get(f"{p.scheme}://{host}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=15)
            if r.status_code >= 400:
                rp = None                        # no robots.txt: allowed
            else:
                rp.parse(r.text.splitlines())
        except requests.RequestException:
            rp = False                           # can't read robots.txt: be cautious, skip the site
        _robots[host] = rp
    rp = _robots[host]
    if rp is None:
        return True
    if rp is False:
        return False
    return rp.can_fetch(USER_AGENT, url)


def fetch(url: str) -> dict:
    """{'url', 'status': ok|robots|http_<code>|error|empty, 'title', 'date', 'text'}; cached."""
    hit = cached(url)
    if hit:
        return hit
    out = {"url": url, "status": "error", "title": "", "date": "", "text": ""}
    if not allowed(url):
        out["status"] = "robots"
    else:
        host = urlsplit(url).netloc
        for attempt in range(3):
            try:
                _polite(host)
                r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
                if r.status_code != 200:
                    out["status"] = f"http_{r.status_code}"
                    if r.status_code in (403, 404, 410, 451):
                        break
                    time.sleep(2 * (attempt + 1))
                    continue
                import trafilatura
                doc = trafilatura.bare_extraction(r.text, url=url, with_metadata=True, include_comments=False,
                                                  include_tables=False, favor_precision=True)
                if doc is not None and not isinstance(doc, dict):
                    doc = doc.as_dict()
                text = (doc or {}).get("text") or ""
                out.update(status="ok" if text.strip() else "empty", title=(doc or {}).get("title") or "",
                           date=(doc or {}).get("date") or "", text=text)
                break
            except requests.RequestException:
                out["status"] = "error"
                time.sleep(2 * (attempt + 1))
    ARTICLE_CACHE.mkdir(parents=True, exist_ok=True)
    out["fetched_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (ARTICLE_CACHE / f"{_key(url)}.json").write_text(json.dumps(out, ensure_ascii=False))
    return out
