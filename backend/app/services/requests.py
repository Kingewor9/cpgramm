from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo import ReturnDocument

from .. import economy
from .. import telegram as tg
from ..errors import ServiceError
from ..utils import aware, parse_oid, utcnow
from . import coins, notify, slots
from .users import subscription_state

MIN_LEAD = timedelta(minutes=30)      # earliest a promo can start from now
ACCEPT_CUTOFF = timedelta(minutes=5)  # pending requests expire this long before start
MAX_DAYS_AHEAD = 14


def _start_at(date: str, time: str) -> datetime:
    try:
        return datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        raise ServiceError("Invalid date or time.", 422)


async def create_request(db, user: dict, *, from_channel_id: str, target_channel_id: str,
                         promo_id: str, date: str, time: str, hours: int) -> dict:
    if not subscription_state(user)["active"]:
        raise ServiceError("Your free trial has ended. Subscribe to keep sending promos.", 402)

    f_id, t_id = parse_oid(from_channel_id), parse_oid(target_channel_id)
    mine = f_id and await db.channels.find_one({"_id": f_id, "owner_id": user["_id"]})
    target = t_id and await db.channels.find_one({"_id": t_id})
    if not mine or not target:
        raise ServiceError("Channel not found.", 404)
    if mine["status"] != "approved" or not mine.get("bot_active"):
        raise ServiceError("Your channel must be approved with the bot active before sending promos.", 409)
    if target["status"] != "approved" or not target.get("bot_active"):
        raise ServiceError("That channel is not available for cross promotions.", 409)
    if target["owner_id"] == user["_id"]:
        raise ServiceError("You cannot send a promo to your own channel.", 422)
    if target.get("niche") != mine.get("niche"):
        raise ServiceError("Channels can only cross promote inside the same niche.", 422)

    owner = await db.users.find_one({"_id": target["owner_id"]})
    if not owner or not subscription_state(owner)["active"]:
        raise ServiceError("That channel's admin is not active right now.", 409)

    promo = next((p for p in mine.get("promos", []) if p["id"] == promo_id), None)
    if not promo:
        raise ServiceError("Choose one of your saved promos.", 422)
    if hours not in target.get("hours", []):
        raise ServiceError("That duration is not accepted by this channel.", 422)

    start = _start_at(date, time)
    now = utcnow()
    if start < now + MIN_LEAD:
        raise ServiceError("Pick a time at least 30 minutes from now.", 422)
    if start > now + timedelta(days=MAX_DAYS_AHEAD):
        raise ServiceError(f"You can book up to {MAX_DAYS_AHEAD} days ahead.", 422)
    if start.weekday() not in target.get("days", []) or time not in target.get("times", []):
        raise ServiceError("That day or time is not accepted by this channel.", 422)

    end = start + timedelta(hours=hours)
    d0, d1 = slots.day_bounds(date)
    if await slots.slots_used(db, target["_id"], d0, d1) >= target.get("max_slots", 1):
        raise ServiceError("All slots on that day are booked. Choose another day.", 409)
    if await slots.has_overlap(db, target["_id"], start, end):
        raise ServiceError("That time overlaps another promo on this channel.", 409)

    cost = economy.price_for(hours)
    rid = ObjectId()
    try:
        await coins.debit(db, user["_id"], cost, "promo_request", ref=str(rid),
                          meta={"target": target["title"], "hours": hours})
    except coins.InsufficientCoins:
        raise ServiceError(f"Not enough CP coins. This promo costs {cost:,}.", 402)

    doc = {
        "_id": rid, "sender_id": user["_id"], "sender_channel_id": mine["_id"],
        "target_channel_id": target["_id"], "target_owner_id": target["owner_id"],
        "hours": hours, "cost": cost, "start_at": start, "end_at": end,
        "sender_promo": promo, "target_promo": None,
        "status": "pending", "campaign_status": None, "decline_reason": None,
        "created_at": now, "responded_at": None, "posts": [],
    }
    try:
        await db.requests.insert_one(doc)
    except Exception:
        await coins.credit(db, user["_id"], cost, "refund", ref=f"create-fail:{rid}")
        raise

    await notify.notify(
        target["owner_id"],
        f"📥 <b>New promo request</b>\n<b>{notify.esc(mine['title'])}</b> wants to cross promote on "
        f"<b>{notify.esc(target['title'])}</b> for {hours}h.",
        path="promos",
    )
    return doc


async def accept_request(db, user: dict, rid: ObjectId, promo_id: str) -> dict:
    r = await db.requests.find_one({"_id": rid})
    if not r or r["target_owner_id"] != user["_id"]:
        raise ServiceError("Request not found.", 404)
    if r["status"] != "pending":
        raise ServiceError("This request was already answered.", 409)
    now = utcnow()
    if aware(r["start_at"]) - now <= ACCEPT_CUTOFF:
        raise ServiceError("Too late to accept. This request is about to expire.", 409)

    mine = await db.channels.find_one({"_id": r["target_channel_id"]})
    sender_ch = await db.channels.find_one({"_id": r["sender_channel_id"]})
    if not mine or not sender_ch:
        raise ServiceError("One of the channels no longer exists.", 409)
    promo = next((p for p in mine.get("promos", []) if p["id"] == promo_id), None)
    if not promo:
        raise ServiceError("Choose one of your saved promos.", 422)

    for ch in (mine, sender_ch):
        ok, reason = await tg.bot_admin_check(ch["tg_chat_id"])
        if not ok:
            who = "Your" if ch["_id"] == mine["_id"] else "The sender's"
            raise ServiceError(f"{who} channel: {reason}", 409)

    # The sender's channel will host your promo, so it needs room that day too.
    d0, d1 = slots.day_bounds(r["start_at"].strftime("%Y-%m-%d"))
    if await slots.slots_used(db, sender_ch["_id"], d0, d1) >= sender_ch.get("max_slots", 1):
        raise ServiceError("The sender's channel has no free slot that day.", 409)
    if await slots.has_overlap(db, sender_ch["_id"], r["start_at"], r["end_at"]):
        raise ServiceError("The sender's channel is busy at that time.", 409)

    claimed = await db.requests.find_one_and_update(
        {"_id": rid, "status": "pending"},
        {"$set": {"status": "accepted", "campaign_status": "scheduled", "target_promo": promo, "responded_at": now}},
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        raise ServiceError("This request was already answered.", 409)

    # The accepting admin receives the coins the sender spent.
    await coins.credit(db, user["_id"], r["cost"], "promo_accept_credit", ref=str(rid),
                       meta={"from": sender_ch["title"]})
    await notify.notify(
        r["sender_id"],
        f"✅ <b>Request accepted</b>\n<b>{notify.esc(mine['title'])}</b> accepted your promo. "
        f"It goes live automatically at the scheduled time.",
        path="home",
    )
    return claimed


async def decline_request(db, user: dict, rid: ObjectId, reason: str) -> dict:
    reason = reason.strip()
    if len(reason) < 3:
        raise ServiceError("Give a short reason for declining.", 422)
    r = await db.requests.find_one({"_id": rid})
    if not r or r["target_owner_id"] != user["_id"]:
        raise ServiceError("Request not found.", 404)
    claimed = await db.requests.find_one_and_update(
        {"_id": rid, "status": "pending"},
        {"$set": {"status": "declined", "decline_reason": reason[:300], "responded_at": utcnow()}},
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        raise ServiceError("This request was already answered.", 409)
    await coins.credit(db, r["sender_id"], r["cost"], "refund", ref=f"decline:{rid}")
    target = await db.channels.find_one({"_id": r["target_channel_id"]})
    await notify.notify(
        r["sender_id"],
        f"❌ <b>Request declined</b>\n{notify.esc(target['title'] if target else 'The channel')} declined your promo.\n"
        f"Reason: {notify.esc(reason)}\nYour {r['cost']:,} CP coins were refunded.",
        path="promos",
    )
    return claimed


async def expire_pending(db) -> int:
    n = 0
    cutoff = utcnow() + ACCEPT_CUTOFF
    async for r in db.requests.find({"status": "pending", "start_at": {"$lte": cutoff}}).limit(100):
        claimed = await db.requests.find_one_and_update(
            {"_id": r["_id"], "status": "pending"},
            {"$set": {"status": "expired", "responded_at": utcnow()}},
        )
        if not claimed:
            continue
        await coins.credit(db, r["sender_id"], r["cost"], "refund", ref=f"expire:{r['_id']}")
        await notify.notify(
            r["sender_id"],
            f"⌛ <b>Request expired</b>\nNobody answered in time. Your {r['cost']:,} CP coins were refunded.",
            path="promos",
        )
        n += 1
    return n
