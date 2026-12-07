"""Subscriber + average 24h views for PUBLIC channels.

The Bot API does not expose post views, so we read the public preview page
(https://t.me/s/<username>). Private channels return None; plug a Telethon/
MTProto provider in here later if you need them.
"""
import re
from datetime import datetime, timedelta, timezone

import httpx

_VIEWS = re.compile(r'tgme_widget_message_views">\s*([\d.,]+\s*[KMkm]?)\s*<')
_TIME = re.compile(r'<time[^>]*datetime="([^"]+)"')
_SUBS = re.compile(
    r'<span class="counter_value">([^<]+)</span>\s*<span class="counter_type">subscribers?</span>', re.I
)


def parse_count(s: str) -> int:
    s = s.strip().replace(",", "").replace(" ", "")
    mult = 1
    if s and s[-1] in "Kk":
        mult, s = 1_000, s[:-1]
    elif s and s[-1] in "Mm":
        mult, s = 1_000_000, s[:-1]
    return int(float(s) * mult)


def parse_posts(html: str) -> list[tuple[datetime, int]]:
    posts = []
    for block in html.split("tgme_widget_message_wrap")[1:]:
        v, t = _VIEWS.search(block), _TIME.search(block)
        if not v or not t:
            continue
        try:
            when = datetime.fromisoformat(t.group(1))
            views = parse_count(v.group(1))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        posts.append((when, views))
    return posts


def average_views(posts, now: datetime | None = None) -> tuple[int | None, str]:
    now = now or datetime.now(timezone.utc)
    if not posts:
        return None, "none"
    recent = [v for t, v in posts if now - t <= timedelta(hours=24)]
    if recent:
        return round(sum(recent) / len(recent)), "24h"
    last = [v for _, v in sorted(posts, reverse=True)[:5]]
    return round(sum(last) / len(last)), "last5"  # nothing posted in 24h


def parse_subscribers(html: str) -> int | None:
    m = _SUBS.search(html)
    if not m:
        return None
    try:
        return parse_count(m.group(1))
    except ValueError:
        return None


async def public_channel_stats(username: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
            r = await c.get(f"https://t.me/s/{username}")
        if r.status_code != 200:
            return None
    except httpx.HTTPError:
        return None
    avg, basis = average_views(parse_posts(r.text))
    return {"subscribers": parse_subscribers(r.text), "avg_views_24h": avg, "views_basis": basis}
