from fastapi import APIRouter, Depends

from ..db import get_db
from ..deps import get_current_user
from ..errors import ServiceError
from ..services.serialize import hydrate_requests

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])

GROUPS = {
    "scheduled": (["scheduled", "starting"], ("start_at", 1)),
    "active": (["active", "ending"], ("end_at", 1)),
    "completed": (["completed", "failed"], ("ended_at", -1)),
}


@router.get("")
async def campaigns(status: str = "scheduled", user: dict = Depends(get_current_user)):
    if status not in GROUPS:
        raise ServiceError("Unknown tab.", 422)
    db = get_db()
    me = user["_id"]
    states, (field, direction) = GROUPS[status]
    rows = await db.requests.find({
        "status": "accepted", "campaign_status": {"$in": states},
        "$or": [{"sender_id": me}, {"target_owner_id": me}],
    }).sort(field, direction).limit(50).to_list(50)
    return await hydrate_requests(db, rows, me)
