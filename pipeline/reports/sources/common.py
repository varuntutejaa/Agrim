"""Shared pieces for the report collectors: the item shape, canonical URLs, dedupe.

Every collector returns items:
  {url, title, outlet, published_at (ISO date or datetime), text_or_snippet, source}
"""
import re
from datetime import date, timedelta
from urllib.parse import urlsplit, urlunsplit

ENGLISH_TERMS = ['waterlogging', 'waterlogged', 'flooded', '"knee-deep"', 'underpass']
HINDI_TERMS = ['जलभराव']
PLACES_EN = ['Gurugram', 'Gurgaon']
PLACES_HI = ['गुरुग्राम', 'गुड़गांव']
SYNDICATED_TITLE_RATIO = 90      # near-identical titles = one story (wire copy reprinted)


def monsoon_windows(start: date, end: date, days: int = 15) -> list[tuple[date, date]]:
    """Date windows covering only June-September between start and end."""
    out, d = [], start
    while d <= end:
        if 6 <= d.month <= 9:
            e = min(d + timedelta(days=days - 1), end)
            # Don't run a window past the end of September.
            if e.month > 9:
                e = date(d.year, 9, 30)
            out.append((d, e))
            d = e + timedelta(days=1)
        else:
            d = date(d.year + (d.month > 9), 6, 1)
    return out


def canonical_url(url: str) -> str:
    """Same article, different address: drop query, fragment, www./m./amp. and /amp endings."""
    p = urlsplit(url.strip())
    host = re.sub(r"^(www\.|m\.|amp\.)", "", p.netloc.lower())
    path = re.sub(r"(/amp/?|\.amp|/amp\.html)$", "", p.path.rstrip("/")) or "/"
    return urlunsplit(("https", host, path, "", ""))


def outlet_of(url: str) -> str:
    return re.sub(r"^(www\.|m\.|amp\.)", "", urlsplit(url).netloc.lower())


def _norm_title(t: str) -> str:
    t = re.sub(r"\s[-|–]\s[^-|–]{2,60}$", "", t or "")      # drop " - Outlet Name" suffixes
    return re.sub(r"\W+", " ", t.lower()).strip()


def dedupe(items: list[dict]) -> list[dict]:
    """One item per article (canonical URL); near-identical titles become one story.

    Each kept item gets `outlets` (every outlet that carried the story) and
    `story_id`; syndicated wire copies (PTI/ANI reprints) count once.
    """
    from rapidfuzz import fuzz
    by_url = {}
    for it in items:
        k = canonical_url(it["url"])
        if k not in by_url:
            by_url[k] = {**it, "url_canonical": k}
    stories: list[dict] = []
    for it in by_url.values():
        nt = _norm_title(it.get("title", ""))
        for s in stories:
            if nt and fuzz.ratio(nt, s["_nt"]) >= SYNDICATED_TITLE_RATIO:
                s["outlets"].add(it["outlet"])
                s["copies"].append(it["url"])
                break
        else:
            stories.append({**it, "_nt": nt, "outlets": {it["outlet"]}, "copies": [it["url"]]})
    out = []
    for i, s in enumerate(stories, 1):
        s = {k: v for k, v in s.items() if k != "_nt"}
        s["outlets"] = sorted(s["outlets"])
        s["story_id"] = i
        out.append(s)
    return out
