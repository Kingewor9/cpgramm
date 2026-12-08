import math
from datetime import datetime, timedelta

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from .. import economy
from ..utils import aware, utcnow
from . import coins


def subscription_state(user: dict) -> dict:
    now = utcnow()
    raw_plan = user.get("plan") or "free"
    ends = aware(user.get("plan_ends_at"))
    if raw_plan in economy.PAID_PLANS and ends and ends > now:
        plan = economy.PLANS[raw_plan]
        days_left = max(1, math.ceil((ends - now).total_seconds() / 86400))
        return {
            "plan": plan["id"],
            "plan_name": plan["name"],
            "tier": plan["tier"],
            "is_paid": True,
            "ends_at": ends.isoformat(),
            "days_left": days_left,
            "max_channels": plan["max_channels"],
            "max_promos": plan["max_promos"],
        }
    free = economy.PLANS["free"]
    return {
        "plan": free["id"],
        "plan_name": free["name"],
        "tier": free["tier"],
        "is_paid": False,
        "ends_at": None,
        "days_left": None,
        "max_channels": free["max_channels"],
        "max_promos": free["max_promos"],
    }


def can_subscribe_to(user: dict, target_plan_id: str) -> str | None:
    if target_plan_id not in economy.PAID_PLANS:
        return "Choose a paid subscription plan."
    state = subscription_state(user)
    target = economy.PLANS[target_plan_id]
    if state["is_paid"] and target["tier"] < state["tier"]:
        return f"You currently have an active {state['plan_name']} plan. You can renew it or upgrade to a higher plan."
    return None


async def get_or_create(db: AsyncIOMotorDatabase, tg_user: dict) -> dict:
    now = utcnow()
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
                "plan": "free",
                "plan_ends_at": None,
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


async def activate_plan(db: AsyncIOMotorDatabase, user_id: int, plan_id: str) -> datetime:
    plan = economy.get_plan(plan_id)
    if plan_id not in economy.PAID_PLANS:
        raise ValueError(f"Cannot activate non-paid plan: {plan_id}")
    user = await db.users.find_one({"_id": user_id}) or {}
    now = utcnow()
    state = subscription_state(user)
    current_end = aware(user.get("plan_ends_at"))
    base = max(now, current_end) if (state["is_paid"] and current_end) else now
    new_end = base + timedelta(days=plan["days"])
    await db.users.update_one(
        {"_id": user_id},
        {"$set": {"plan": plan_id, "plan_ends_at": new_end}},
    )
    return new_end
