from datetime import timedelta

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from .. import economy
from ..utils import aware, utcnow
from . import coins


def subscription_state(user: dict) -> dict:
    now = utcnow()
    trial_ends = aware(user.get("trial_ends_at"))
    sub_ends = aware(user.get("subscription_ends_at"))
    paid_active = bool(sub_ends and sub_ends > now)
    trial_active = bool(trial_ends and trial_ends > now) and not paid_active
    ends = sub_ends if paid_active else trial_ends
    return {
        "active": paid_active or trial_active,
        "in_trial": trial_active,
        "ends_at": ends.isoformat() if ends else None,
    }


async def get_or_create(db: AsyncIOMotorDatabase, tg_user: dict) -> dict:
    now = utcnow()
    trial_end = now + timedelta(days=economy.TRIAL_DAYS)
    user = await db.users.find_one_and_update(
        {"_id": tg_user["id"]},
        {
            "$set": {
                "first_name": tg_user.get("first_name", ""),
                "username": tg_user.get("username"),
                "last_seen_at": now,
            },
            "$setOnInsert": {
                "coins": 0,
                "created_at": now,
                "trial_ends_at": trial_end,
                "subscription_ends_at": None,
                "access_until": trial_end,
                "welcome_granted": False,
            },
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    if not user.get("welcome_granted"):
        await coins.credit(db, user["_id"], economy.WELCOME_BONUS, "welcome_bonus", ref="welcome")
        user = await db.users.find_one_and_update(
            {"_id": user["_id"]}, {"$set": {"welcome_granted": True}}, return_document=ReturnDocument.AFTER
        )
    return user


async def extend_subscription(db: AsyncIOMotorDatabase, user_id: int) -> None:
    user = await db.users.find_one({"_id": user_id})
    now = utcnow()
    base = max(now, aware(user.get("subscription_ends_at")) or now)
    new_end = base + timedelta(days=economy.SUBSCRIPTION_DAYS)
    access = max(new_end, aware(user.get("access_until")) or new_end)
    await db.users.update_one(
        {"_id": user_id}, {"$set": {"subscription_ends_at": new_end, "access_until": access}}
    )
