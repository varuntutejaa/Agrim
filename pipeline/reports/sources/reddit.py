"""Reddit, through the official API (OAuth, PRAW). Skips cleanly without keys.

Needs REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in .env (a "script" app from
https://www.reddit.com/prefs/apps). Searches r/gurgaon, r/Gurugram, r/delhi and
r/india for the same keywords as the news search.

Privacy: only the post URL, title, text and date are kept. Never the author's
username, flair or profile link.
"""
import os
from datetime import date, datetime, timezone

from pipeline.config import USER_AGENT

SUBREDDITS = ["gurgaon", "Gurugram", "delhi", "india"]
QUERY = '(Gurugram OR Gurgaon) (waterlogging OR waterlogged OR flooded OR "knee-deep" OR underpass)'


def collect(start: date, end: date, log=print) -> list[dict]:
    cid, secret = os.getenv("REDDIT_CLIENT_ID"), os.getenv("REDDIT_CLIENT_SECRET")
    if not (cid and secret):
        log("  reddit: skipped: no REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET in .env")
        return []
    import praw
    r = praw.Reddit(client_id=cid, client_secret=secret, user_agent=USER_AGENT, check_for_async=False)
    items = []
    for sub in SUBREDDITS:
        try:
            for post in r.subreddit(sub).search(QUERY, sort="new", time_filter="all", limit=250):
                d = datetime.fromtimestamp(post.created_utc, tz=timezone.utc).date()
                if not (start <= d <= end):
                    continue
                items.append({"url": f"https://www.reddit.com{post.permalink}", "title": post.title,
                              "outlet": f"reddit.com/r/{sub}", "published_at": d.isoformat(),
                              "text_or_snippet": (post.selftext or "")[:5000], "source": "reddit", "lang": "en"})
        except Exception as e:  # noqa: BLE001 - one subreddit failing shouldn't stop the run
            log(f"  reddit r/{sub}: {type(e).__name__}: {e}")
    return items
