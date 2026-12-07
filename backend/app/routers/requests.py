from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..db import get_db
from ..deps import get_current_user
from ..errors import ServiceError
from ..services import requests as svc
from ..services.serialize import hydrate_requests
from ..utils import parse_oid

router = APIRouter(prefix="/api/requests", tags=["requests"])

TABS = {"pending": ["pending"], "accepted": ["accepted"], "declined": ["declined", "expired"]}


class SendIn(BaseModel):
    from_channel_id: str
    target_channel_id: str
    promo_id: str
    date: str
    time: str
    hours: int


class AcceptIn(BaseModel):
    promo_id: str


class DeclineIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _rid(value: str):
    oid = parse_oid(value)
    if not oid:
        raise ServiceError("Request not found.", 404)
    return oid


@router.get("")
async def list_requests(status: str = "pending", user: dict = Depends(get_current_user)):
    db = get_db()
    if status not in TABS:
        raise ServiceError("Unknown tab.", 422)
    me = user["_id"]
    rows = await db.requests.find({
        "status": {"$in": TABS[status]}, "$or": [{"sender_id": me}, {"target_owner_id": me}],
    }).sort("created_at", -1).limit(100).to_list(100)
    return await hydrate_requests(db, rows, me)


@router.post("")
async def send(body: SendIn, user: dict = Depends(get_current_user)):
    db = get_db()
    doc = await svc.create_request(db, user, **body.model_dump())
    fresh = await db.users.find_one({"_id": user["_id"]}, {"coins": 1})
    return {"id": str(doc["_id"]), "coins": fresh["coins"]}


@router.post("/{rid}/accept")
async def accept(rid: str, body: AcceptIn, user: dict = Depends(get_current_user)):
    await svc.accept_request(get_db(), user, _rid(rid), body.promo_id)
    return {"ok": True}


@router.post("/{rid}/decline")
async def decline(rid: str, body: DeclineIn, user: dict = Depends(get_current_user)):
    await svc.decline_request(get_db(), user, _rid(rid), body.reason)
    return {"ok": True}
