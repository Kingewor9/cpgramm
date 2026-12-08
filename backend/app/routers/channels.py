import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from .. import economy
from .. import telegram as tg
from ..db import get_db
from ..deps import get_current_user
from ..errors import ServiceError
from ..niches import NICHES
from ..config import get_settings
from ..services import channels as ch
from ..services import notify
from ..services.users import subscription_state
from ..utils import parse_oid, utcnow
from ..validators import valid_time, validate_image_url, validate_promo_link

router = APIRouter(prefix="/api", tags=["channels"])


class LookupIn(BaseModel):
    query: str = Field(min_length=3, max_length=200)


class ProfileIn(BaseModel):
    niche: str
    days: list[int] = Field(min_length=1)
    times: list[str] = Field(min_length=1, max_length=48)
    hours: list[int] = Field(min_length=1)
    max_slots: int = Field(ge=1, le=12)

    @field_validator("niche")
    @classmethod
    def _niche(cls, v):
        if v not in NICHES:
            raise ValueError("Choose a niche from the list")
        return v

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("Invalid day")
        return sorted(set(v))

    @field_validator("times")
    @classmethod
    def _times(cls, v):
        if not all(valid_time(t) for t in v):
            raise ValueError("Invalid time")
        return sorted(set(v))

    @field_validator("hours")
    @classmethod
    def _hours(cls, v):
        if any(h not in economy.DURATION_PRICES for h in v):
            raise ValueError("Invalid duration")
        return sorted(set(v))


class PromoIn(BaseModel):
    id: str | None = None
    image_url: str
    text: str = Field(min_length=1, max_length=1000)
    link: str
    cta: str = Field(min_length=1, max_length=32)


class PromosIn(BaseModel):
    promos: list[PromoIn] = Field(max_length=economy.MAX_PROMOS_CAP)


def _clean_promo(p: PromoIn, channel: dict, index: int = 1) -> dict:
    try:
        return {
            "id": p.id or uuid.uuid4().hex[:8],
            "image_url": validate_image_url(p.image_url),
            "text": p.text.strip(),
            "link": validate_promo_link(p.link, is_private=channel["is_private"], username=channel.get("username")),
            "cta": p.cta.strip(),
        }
    except ValueError as e:
        raise ServiceError(f"Promo {index}: {e}", 422)


async def own_channel(db, user: dict, cid: str) -> dict:
    oid = parse_oid(cid)
    c = oid and await db.channels.find_one({"_id": oid, "owner_id": user["_id"]})
    if not c:
        raise ServiceError("Channel not found.", 404)
    return c


@router.get("/niches")
async def niches():
    return NICHES


@router.post("/channels/lookup")
async def lookup(body: LookupIn, user: dict = Depends(get_current_user)):
    db = get_db()
    d = await ch.fetch_channel_details(body.query)
    existing = await db.channels.find_one({"tg_chat_id": d["tg_chat_id"], "owner_id": user["_id"]})
    return {
        **{k: d[k] for k in ("title", "username", "is_private", "subscribers", "avg_views_24h", "views_basis")},
        "photo_url": ch.photo_url({"_id": existing["_id"], "photo_file_id": d["photo_file_id"]}) if existing else None,
        "tg_chat_id": d["tg_chat_id"],
        "already_added": bool(existing),
        "channel_id": str(existing["_id"]) if existing else None,
    }


@router.post("/channels")
async def add_channel(body: LookupIn, user: dict = Depends(get_current_user)):
    db = get_db()
    d = await ch.fetch_channel_details(body.query)
    existing = await db.channels.find_one({"tg_chat_id": d["tg_chat_id"], "owner_id": user["_id"]})
    if existing:
        return ch.owner_channel(existing)
    sub = subscription_state(user)
    owned_count = await db.channels.count_documents({"owner_id": user["_id"]})
    if owned_count >= sub["max_channels"]:
        raise ServiceError(
            f"Your {sub['plan_name']} plan allows up to {sub['max_channels']} "
            f"channel{'s' if sub['max_channels'] != 1 else ''}. Upgrade your plan to add more.",
            403,
        )
    if await db.channels.find_one({"tg_chat_id": d["tg_chat_id"], "verified": True}):
        raise ServiceError("This channel is already connected by another admin.", 409)
    doc = {
        **d, "owner_id": user["_id"], "status": "draft", "verified": False, "bot_active": False,
        "niche": None, "days": [], "times": [], "hours": [], "max_slots": 3, "promos": [],
        "mod_comment": None, "created_at": utcnow(),
    }
    res = await db.channels.insert_one(doc)
    doc["_id"] = res.inserted_id
    return ch.owner_channel(doc)


@router.get("/channels/mine")
async def my_channels(user: dict = Depends(get_current_user)):
    rows = await get_db().channels.find({"owner_id": user["_id"]}).sort("created_at", -1).to_list(50)
    return [ch.owner_channel(c) for c in rows]


@router.get("/channels/{cid}")
async def get_channel(cid: str, user: dict = Depends(get_current_user)):
    return ch.owner_channel(await own_channel(get_db(), user, cid))


@router.put("/channels/{cid}/profile")
async def save_profile(cid: str, body: ProfileIn, user: dict = Depends(get_current_user)):
    db = get_db()
    c = await own_channel(db, user, cid)
    fields = body.model_dump()
    await db.channels.update_one({"_id": c["_id"]}, {"$set": fields})
    return ch.owner_channel({**c, **fields})


@router.put("/channels/{cid}/promos")
async def save_promos(cid: str, body: PromosIn, user: dict = Depends(get_current_user)):
    db = get_db()
    c = await own_channel(db, user, cid)
    sub = subscription_state(user)
    if len(body.promos) > sub["max_promos"]:
        raise ServiceError(
            f"Your {sub['plan_name']} plan allows up to {sub['max_promos']} "
            f"promo{'s' if sub['max_promos'] != 1 else ''} per channel. Upgrade your plan to save more.",
            403,
        )
    clean = [_clean_promo(p, c, i) for i, p in enumerate(body.promos, start=1)]
    await db.channels.update_one({"_id": c["_id"]}, {"$set": {"promos": clean}})
    return ch.owner_channel({**c, "promos": clean})


@router.post("/channels/{cid}/promos/preview")
async def preview_promo(cid: str, body: PromoIn, user: dict = Depends(get_current_user)):
    db = get_db()
    c = await own_channel(db, user, cid)
    promo = _clean_promo(body, c)
    try:
        await tg.send_message(user["_id"], "👀 <b>Promo preview</b>\nThis is how your promo will appear:")
        await tg.send_promo(user["_id"], promo)
    except tg.TelegramError as e:
        raise ServiceError(
            "Could not send the preview. Open a chat with @cpgramm_bot and tap Start, then try again.", 502
        ) from e
    return {"ok": True}


@router.post("/channels/{cid}/verify-bot")
async def verify_bot(cid: str, user: dict = Depends(get_current_user)):
    db = get_db()
    c = await own_channel(db, user, cid)
    ok, reason = await tg.bot_admin_check(c["tg_chat_id"])
    if not ok:
        return {"ok": False, "reason": reason}
    try:
        m = await tg.get_chat_member(c["tg_chat_id"], user["_id"])
    except tg.TelegramError:
        m = {}
    if m.get("status") not in ("creator", "administrator"):
        return {"ok": False, "reason": "You must be an admin of this channel to connect it."}
    if await db.channels.find_one({"tg_chat_id": c["tg_chat_id"], "verified": True, "_id": {"$ne": c["_id"]}}):
        raise ServiceError("This channel is already connected by another admin.", 409)
    await db.channels.update_one({"_id": c["_id"]}, {"$set": {"verified": True, "bot_active": True}})
    try:
        c = await ch.refresh_stats(db, c)
    except ServiceError:
        pass
    return {"ok": True, "reason": ""}


@router.post("/channels/{cid}/submit")
async def submit(cid: str, user: dict = Depends(get_current_user)):
    db = get_db()
    c = await own_channel(db, user, cid)
    if c["status"] not in ("draft", "declined"):
        raise ServiceError("This channel was already submitted.", 409)
    if not (c.get("niche") and c.get("days") and c.get("times") and c.get("hours")):
        raise ServiceError("Finish the availability settings first.", 422)
    if not c.get("promos"):
        raise ServiceError("Save at least one promo first.", 422)
    ok, reason = await tg.bot_admin_check(c["tg_chat_id"])
    if not ok or not c.get("verified"):
        raise ServiceError(reason or "Activate the bot on your channel first.", 422)
    try:
        c = await ch.refresh_stats(db, c)
    except ServiceError:
        pass
    await db.channels.update_one(
        {"_id": c["_id"]}, {"$set": {"status": "pending", "submitted_at": utcnow(), "mod_comment": None}}
    )
    await notify.notify(
        get_settings().admin_telegram_id,
        f"🆕 <b>Channel waiting for review</b>\n{notify.esc(c['title'])} — {c.get('subscribers') or '?'} subscribers",
        path="admin", button="Review",
    )
    return {"status": "pending"}


@router.delete("/channels/{cid}")
async def delete_channel(cid: str, user: dict = Depends(get_current_user)):
    db = get_db()
    c = await own_channel(db, user, cid)
    busy = await db.requests.count_documents({
        "$or": [{"target_channel_id": c["_id"]}, {"sender_channel_id": c["_id"]}],
        "$and": [{"$or": [{"status": "pending"},
                          {"status": "accepted", "campaign_status": {"$in": ["scheduled", "starting", "active", "ending"]}}]}],
    })
    if busy:
        raise ServiceError("This channel has pending or running promos. Wait until they finish.", 409)
    await db.channels.delete_one({"_id": c["_id"]})
    return {"ok": True}
