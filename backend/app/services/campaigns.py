import logging

from pymongo import ReturnDocument

from .. import economy
from .. import telegram as tg
from ..utils import aware, utcnow
from . import coins, notify

log = logging.getLogger("cpgram.campaigns")


async def _fail(db, r: dict, reason: str) -> None:
    await db.requests.update_one(
        {"_id": r["_id"]}, {"$set": {"campaign_status": "failed", "fail_reason": reason, "ended_at": utcnow()}}
    )
    await coins.credit(db, r["sender_id"], r["cost"], "refund", ref=f"fail:{r['_id']}")
    legacy_credit = await db.ledger.find_one({
        "user_id": r["target_owner_id"], "kind": "promo_accept_credit", "ref": str(r["_id"]),
    })
    if legacy_credit:
        try:
            await coins.debit(db, r["target_owner_id"], r["cost"], "reversal", ref=f"fail:{r['_id']}")
        except (coins.InsufficientCoins, LookupError):
            pass
    for uid in (r["sender_id"], r["target_owner_id"]):
        await notify.notify(
            uid, "⚠️ <b>A cross promo could not run</b>\nThe bot could not post it, so it was cancelled. "
                 "Sender coins were refunded.", path="home",
        )
    log.warning("campaign %s failed: %s", r["_id"], reason)


async def start_due(db) -> None:
    now = utcnow()
    async for r in db.requests.find(
        {"status": "accepted", "campaign_status": "scheduled", "start_at": {"$lte": now}}
    ).limit(50):
        claimed = await db.requests.find_one_and_update(
            {"_id": r["_id"], "campaign_status": "scheduled"},
            {"$set": {"campaign_status": "starting"}},
            return_document=ReturnDocument.AFTER,
        )
        if not claimed:
            continue
        if now >= aware(r["end_at"]):
            await _fail(db, r, "missed window")
            continue
        sender_ch = await db.channels.find_one({"_id": r["sender_channel_id"]})
        target_ch = await db.channels.find_one({"_id": r["target_channel_id"]})
        posts: list[dict] = []
        try:
            m1 = await tg.send_promo(target_ch["tg_chat_id"], r["sender_promo"])
            posts.append({"chat_id": target_ch["tg_chat_id"], "message_id": m1})
            m2 = await tg.send_promo(sender_ch["tg_chat_id"], r["target_promo"])
            posts.append({"chat_id": sender_ch["tg_chat_id"], "message_id": m2})
        except Exception as e:  # noqa: BLE001
            for p in posts:
                try:
                    await tg.delete_message(p["chat_id"], p["message_id"])
                except tg.TelegramError:
                    pass
            await _fail(db, r, str(e))
            continue
        await db.requests.update_one(
            {"_id": r["_id"]}, {"$set": {"campaign_status": "active", "posts": posts, "started_at": utcnow()}}
        )
        for uid, ch in ((r["sender_id"], target_ch), (r["target_owner_id"], sender_ch)):
            await notify.notify(
                uid, f"🚀 <b>Campaign live</b>\nYour promo is now live on <b>{notify.esc(ch['title'])}</b> "
                     f"for {r['hours']}h.", path="home",
            )


async def end_due(db) -> None:
    now = utcnow()
    async for r in db.requests.find(
        {"status": "accepted", "campaign_status": {"$in": ["active", "ending"]}, "end_at": {"$lte": now}}
    ).limit(50):
        if r["campaign_status"] == "active":
            claimed = await db.requests.find_one_and_update(
                {"_id": r["_id"], "campaign_status": "active"},
                {"$set": {"campaign_status": "ending"}},
            )
            if not claimed:
                continue
        for p in r.get("posts", []):
            try:
                await tg.delete_message(p["chat_id"], p["message_id"])
            except tg.TelegramError as e:
                log.info("delete skipped: %s", e)
        legacy_credit = await db.ledger.find_one({
            "user_id": r["target_owner_id"], "kind": "promo_accept_credit", "ref": str(r["_id"]),
        })
        if not legacy_credit:
            await coins.credit(
                db, r["target_owner_id"], r["cost"], "promo_completion_credit", ref=str(r["_id"]),
                meta={"from": r["sender_channel_id"]},
            )
        for uid in (r["sender_id"], r["target_owner_id"]):
            await coins.credit(db, uid, economy.COMPLETION_REWARD, "promo_reward", ref=f"done:{r['_id']}")
        await db.requests.update_one(
            {"_id": r["_id"], "campaign_status": "ending"},
            {"$set": {"campaign_status": "completed", "ended_at": utcnow()}},
        )
        for uid in (r["sender_id"], r["target_owner_id"]):
            await notify.notify(
                uid,
                f"🎉 <b>Cross promo complete</b>\nYou earned {economy.COMPLETION_REWARD} CP coins."
                + (f" The channel owner received {r['cost']:,} CP coins for hosting." if uid == r["sender_id"] else
                   f" You received {r['cost']:,} CP coins for hosting." if not legacy_credit else
                   " Your hosting payout was credited when the request was accepted."),
                path="home",
            )
