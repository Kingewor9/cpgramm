import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends

from .. import economy
from ..db import get_db
from ..deps import get_current_user
from ..errors import ServiceError
from ..services import slots
from ..services.channels import public_channel
from ..services.requests import MAX_DAYS_AHEAD, MIN_LEAD
from ..services.users import subscription_state
from ..utils import parse_oid, utcnow

router = APIRouter(prefix="/api/send", tags=["send"])


async def _my_approved(db, user, cid: str) -> dict:
    oid = parse_oid(cid)
    c = oid and await db.channels.find_one({"_id": oid, "owner_id": user["_id"]})
    if not c or c["status"] != "approved":
        raise ServiceError("Choose one of your approved channels.", 422)
    return c


@router.get("/targets")
async def targets(channel_id: str, q: str = "", user: dict = Depends(get_current_user)):
    db = get_db()
    mine = await _my_approved(db, user, channel_id)
    query: dict = {
        "status": "approved", "bot_active": True, "niche": mine["niche"], "owner_id": {"$ne": user["_id"]},
    }
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"title": rx}, {"username": rx}]
    rows = await db.channels.find(query).sort("subscribers", -1).limit(100).to_list(100)

    owner_ids = list({c["owner_id"] for c in rows})
    owners = {u["_id"]: u async for u in db.users.find({"_id": {"$in": owner_ids}})}
    return [
        public_channel(c) for c in rows
        if c["owner_id"] in owners and subscription_state(owners[c["owner_id"]])["active"]
    ]


@router.get("/targets/{target_id}/availability")
async def availability(target_id: str, from_channel_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    mine = await _my_approved(db, user, from_channel_id)
    tid = parse_oid(target_id)
    t = tid and await db.channels.find_one({"_id": tid, "status": "approved", "bot_active": True})
    if not t or t["owner_id"] == user["_id"] or t.get("niche") != mine.get("niche"):
        raise ServiceError("Channel not available.", 404)

    now = utcnow()
    first = now.replace(hour=0, minute=0, second=0, microsecond=0)
    counts = await slots.day_counts(db, t["_id"], first, first + timedelta(days=MAX_DAYS_AHEAD + 1))
    days = []
    for i in range(MAX_DAYS_AHEAD + 1):
        d = first + timedelta(days=i)
        if d.weekday() not in t.get("days", []):
            continue
        times = []
        for tm in sorted(t.get("times", [])):
            h, m = map(int, tm.split(":"))
            at = d.replace(hour=h, minute=m)
            if now + MIN_LEAD <= at <= now + timedelta(days=MAX_DAYS_AHEAD):
                times.append(tm)
        if not times:
            continue
        used = counts.get(d.strftime("%Y-%m-%d"), 0)
        days.append({
            "date": d.strftime("%Y-%m-%d"), "weekday": d.weekday(), "times": times,
            "slots_used": used, "slots_total": t.get("max_slots", 1), "full": used >= t.get("max_slots", 1),
        })
    return {
        "target": public_channel(t),
        "hours": [{"hours": h, "price": economy.price_for(h)} for h in sorted(t.get("hours", []))],
        "promos": mine.get("promos", []),
        "days": days,
    }
