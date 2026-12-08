from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import economy
from .. import telegram as tg
from ..db import get_db
from ..deps import require_admin
from ..errors import ServiceError
from ..services import broadcast, notify
from ..services import channels as ch
from ..utils import parse_oid, utcnow

router = APIRouter(prefix="/api/admin", tags=["admin"])


class DecideIn(BaseModel):
    approve: bool
    comment: str = Field(min_length=3, max_length=500)


class BroadcastIn(BaseModel):
    text: str
    image_url: str | None = None
    cta_text: str | None = None
    cta_url: str | None = None
    mode: Literal["preview", "now", "schedule"]
    send_at: datetime | None = None


@router.get("/channels")
async def pending_channels(status: str = "pending", admin: dict = Depends(require_admin)):
    rows = await get_db().channels.find({"status": status}).sort("submitted_at", 1).limit(100).to_list(100)
    return [{**ch.owner_channel(c), "owner_id": c["owner_id"]} for c in rows]


@router.post("/channels/{cid}/refresh")
async def refresh(cid: str, admin: dict = Depends(require_admin)):
    db = get_db()
    oid = parse_oid(cid)
    c = oid and await db.channels.find_one({"_id": oid})
    if not c:
        raise ServiceError("Channel not found.", 404)
    return ch.owner_channel(await ch.refresh_stats(db, c))


@router.post("/channels/{cid}/decide")
async def decide(cid: str, body: DecideIn, admin: dict = Depends(require_admin)):
    db = get_db()
    oid = parse_oid(cid)
    c = oid and await db.channels.find_one({"_id": oid})
    if not c or c["status"] != "pending":
        raise ServiceError("This channel is not waiting for review.", 404)
    status = "approved" if body.approve else "declined"
    fields = {"status": status, "mod_comment": body.comment.strip(), "decided_at": utcnow()}
    if body.approve:
        fields["approved_at"] = utcnow()
    await db.channels.update_one({"_id": c["_id"]}, {"$set": fields})
    if body.approve:
        text = f"✅ <b>Channel approved</b>\n{notify.esc(c['title'])} is live on CP Gram.\nNote: {notify.esc(body.comment)}"
    else:
        text = (f"❌ <b>Channel declined</b>\n{notify.esc(c['title'])} was not approved.\n"
                f"Reason: {notify.esc(body.comment)}\nFix the issue and submit again.")
    await notify.notify(c["owner_id"], text, path="home")
    return {"status": status}


@router.post("/broadcast")
async def send_broadcast(body: BroadcastIn, admin: dict = Depends(require_admin)):
    b = body.model_dump(exclude={"mode", "send_at"})
    b["text"] = b["text"].strip()
    b["image_url"] = (b["image_url"] or "").strip() or None
    b["cta_text"] = (b["cta_text"] or "").strip() or None
    b["cta_url"] = (b["cta_url"] or "").strip() or None
    broadcast.validate(b)

    if body.mode == "preview":
        try:
            await broadcast.send_one(admin["_id"], b)
        except tg.TelegramError as e:
            raise ServiceError(f"Telegram rejected the message: {e.description}", 422)
        return {"ok": True}

    send_at = utcnow()
    if body.mode == "schedule":
        if not body.send_at or body.send_at <= utcnow():
            raise ServiceError("Pick a time in the future.", 422)
        send_at = body.send_at
    res = await get_db().broadcasts.insert_one(
        {**b, "status": "pending", "send_at": send_at, "created_at": utcnow(), "sent": 0, "failed": 0}
    )
    return {"ok": True, "id": str(res.inserted_id)}


@router.get("/broadcasts")
async def broadcasts(admin: dict = Depends(require_admin)):
    rows = await get_db().broadcasts.find().sort("created_at", -1).limit(15).to_list(15)
    return [{"id": str(r["_id"]), "text": r["text"][:120], "status": r["status"], "send_at": r["send_at"],
             "sent": r.get("sent", 0), "failed": r.get("failed", 0)} for r in rows]


async def _sum(coll, match: dict, field: str) -> int:
    r = await coll.aggregate([{"$match": match}, {"$group": {"_id": None, "t": {"$sum": field}}}]).to_list(1)
    return int(r[0]["t"]) if r else 0


@router.get("/analytics")
async def analytics(admin: dict = Depends(require_admin)):
    db = get_db()
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = today.replace(day=1)
    count = lambda coll, q: coll.count_documents(q)  # noqa: E731

    accepted = await count(db.requests, {"status": "accepted"})
    declined = await count(db.requests, {"status": "declined"})
    expired = await count(db.requests, {"status": "expired"})
    answered = accepted + declined + expired
    top = await db.channels.aggregate([
        {"$match": {"status": "approved"}}, {"$group": {"_id": "$niche", "n": {"$sum": 1}}},
        {"$sort": {"n": -1}}, {"$limit": 5},
    ]).to_list(5)

    paid_active = await count(db.users, {"plan": {"$in": list(economy.PAID_PLANS)}, "plan_ends_at": {"$gt": now}})
    total_users = await count(db.users, {})
    return {
        "users": {
            "total": total_users,
            "new_today": await count(db.users, {"created_at": {"$gte": today}}),
            "new_month": await count(db.users, {"created_at": {"$gte": month}}),
            "free_plan": total_users - paid_active,
            "paid_active": paid_active,
            "starter_active": await count(db.users, {"plan": "starter", "plan_ends_at": {"$gt": now}}),
            "pro_active": await count(db.users, {"plan": "pro", "plan_ends_at": {"$gt": now}}),
            "agency_active": await count(db.users, {"plan": "agency", "plan_ends_at": {"$gt": now}}),
        },
        "channels": {
            "connected": await count(db.channels, {"status": "approved"}),
            "pending": await count(db.channels, {"status": "pending"}),
            "declined": await count(db.channels, {"status": "declined"}),
            "drafts": await count(db.channels, {"status": "draft"}),
            "new_today": await count(db.channels, {"created_at": {"$gte": today}}),
            "new_month": await count(db.channels, {"created_at": {"$gte": month}}),
            "approved_today": await count(db.channels, {"approved_at": {"$gte": today}}),
            "top_niches": [{"niche": t["_id"], "count": t["n"]} for t in top],
        },
        "promos": {
            "today": await count(db.requests, {"created_at": {"$gte": today}}),
            "month": await count(db.requests, {"created_at": {"$gte": month}}),
            "total": await count(db.requests, {}),
            "pending": await count(db.requests, {"status": "pending"}),
            "scheduled": await count(db.requests, {"campaign_status": {"$in": ["scheduled", "starting"]}}),
            "live_now": await count(db.requests, {"campaign_status": "active"}),
            "completed_today": await count(db.requests, {"campaign_status": "completed", "ended_at": {"$gte": today}}),
            "completed_month": await count(db.requests, {"campaign_status": "completed", "ended_at": {"$gte": month}}),
            "failed": await count(db.requests, {"campaign_status": "failed"}),
            "acceptance_rate": round(accepted * 100 / answered) if answered else None,
        },
        "money": {
            "stars_total": await _sum(db.payments, {}, "$stars"),
            "stars_month": await _sum(db.payments, {"created_at": {"$gte": month}}, "$stars"),
            "coins_in_circulation": await _sum(db.users, {}, "$coins"),
            "coins_purchased": await _sum(db.ledger, {"kind": "coin_purchase"}, "$delta"),
        },
    }
