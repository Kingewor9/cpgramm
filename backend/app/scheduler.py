"""Background loop that runs the whole promo lifecycle on autopilot."""
import asyncio
import logging
from datetime import timedelta

from . import economy
from .config import get_settings
from .db import get_db
from .services import broadcast, campaigns, notify
from .services import requests as req_service
from .utils import utcnow

log = logging.getLogger("cpgram.scheduler")


async def subscription_reminders(db) -> None:
    now = utcnow()
    async for u in db.users.find({
        "plan": {"$in": list(economy.PAID_PLANS)},
        "plan_ends_at": {"$gt": now, "$lte": now + timedelta(days=3)},
    }).limit(200):
        if u.get("reminded_for") == u["plan_ends_at"]:
            continue
        plan = economy.PLANS.get(u.get("plan"), economy.PLANS["starter"])
        await db.users.update_one({"_id": u["_id"]}, {"$set": {"reminded_for": u["plan_ends_at"]}})
        await notify.notify(
            u["_id"],
            f"⏳ <b>Your {plan['name']} plan ends soon</b>\n"
            f"Renew for {plan['stars']:,} ⭐ to keep your plan limits and get {plan['coins_bonus']:,} CP coins.",
            path="subscribe",
        )


async def tick(db) -> None:
    for job in (req_service.expire_pending, campaigns.start_due, campaigns.end_due,
                broadcast.run_due, subscription_reminders):
        try:
            await job(db)
        except Exception:  # noqa: BLE001 - one failing job must not stop the others
            log.exception("scheduler job %s failed", job.__name__)


async def run(stop: asyncio.Event) -> None:
    log.info("scheduler started")
    while not stop.is_set():
        await tick(get_db())
        try:
            await asyncio.wait_for(stop.wait(), timeout=get_settings().tick_seconds)
        except asyncio.TimeoutError:
            pass
