import re

from .. import channel_stats
from .. import telegram as tg
from ..errors import ServiceError


def parse_channel_ref(query: str):
    q = query.strip()
    m = re.match(r"^(?:https?://)?(?:t|telegram)\.me/([A-Za-z][A-Za-z0-9_]{3,31})(?:/\d+)?/?$", q)
    if m:
        return "@" + m.group(1)
    if re.fullmatch(r"-?\d{5,20}", q):
        return int(q) if q.startswith("-") else int(f"-100{q}")
    if re.fullmatch(r"@?[A-Za-z][A-Za-z0-9_]{3,31}", q):
        return "@" + q.lstrip("@")
    raise ServiceError("Enter a channel @username, a t.me link, or the channel ID.", 422)


async def fetch_channel_details(query: str) -> dict:
    ref = parse_channel_ref(query)
    try:
        chat = await tg.get_chat(ref)
    except tg.TelegramError:
        raise ServiceError(
            "Channel not found. For a private channel, add the bot as an admin first, then enter the channel ID.",
            404,
        )
    if chat.get("type") != "channel":
        raise ServiceError("That is not a channel. Only channels can join cross promotions.", 422)

    username = chat.get("username")
    subs = None
    try:
        subs = await tg.get_member_count(chat["id"])
    except tg.TelegramError:
        pass
    stats = await channel_stats.public_channel_stats(username) if username else None
    if subs is None and stats:
        subs = stats["subscribers"]
    return {
        "tg_chat_id": chat["id"],
        "title": chat.get("title", ""),
        "username": username,
        "is_private": username is None,
        "photo_file_id": (chat.get("photo") or {}).get("small_file_id"),
        "subscribers": subs,
        "avg_views_24h": stats["avg_views_24h"] if stats else None,
        "views_basis": stats["views_basis"] if stats else "unavailable",
    }


async def refresh_stats(db, channel: dict) -> dict:
    """Re-read title, photo, subscribers and views from Telegram and save them."""
    ref = channel["username"] and "@" + channel["username"] or channel["tg_chat_id"]
    d = await fetch_channel_details(str(ref) if isinstance(ref, str) else str(ref))
    fields = {k: d[k] for k in ("title", "username", "is_private", "photo_file_id", "subscribers", "avg_views_24h", "views_basis")}
    await db.channels.update_one({"_id": channel["_id"]}, {"$set": fields})
    return {**channel, **fields}


def photo_url(c: dict) -> str | None:
    return f"/api/media/channels/{c['_id']}/photo" if c.get("photo_file_id") else None


def public_channel(c: dict | None) -> dict | None:
    if not c:
        return None
    return {
        "id": str(c["_id"]),
        "title": c.get("title"),
        "username": c.get("username"),
        "is_private": c.get("is_private", False),
        "subscribers": c.get("subscribers"),
        "avg_views_24h": c.get("avg_views_24h"),
        "views_basis": c.get("views_basis"),
        "niche": c.get("niche"),
        "photo_url": photo_url(c),
    }


def owner_channel(c: dict) -> dict:
    return {
        **public_channel(c),
        "tg_chat_id": c["tg_chat_id"],
        "status": c["status"],
        "mod_comment": c.get("mod_comment"),
        "bot_active": c.get("bot_active", False),
        "days": c.get("days", []),
        "times": c.get("times", []),
        "hours": c.get("hours", []),
        "max_slots": c.get("max_slots", 3),
        "promos": c.get("promos", []),
        "created_at": c.get("created_at"),
    }
