"""Google News RSS search: NOT USED.

Checked 4 Dec 2026, both rule it out for an automated pipeline:
  - the feed's own copyright notice says it is "made available solely for the
    purpose of rendering Google News results within a personal feed reader for
    personal, non-commercial use. Any other use of the feed is expressly prohibited";
  - https://news.google.com/robots.txt has "User-agent: *  Disallow: /" (only the
    home page is allowed).
So this collector returns nothing and says why. GDELT covers the same outlets.
"""

REASON = ("skipped: Google News RSS terms allow only personal feed-reader use, and news.google.com "
          "robots.txt disallows automated access")


def collect(start, end, log=print) -> list[dict]:
    log(f"  google_news_rss: {REASON}")
    return []
