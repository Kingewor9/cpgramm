from fastapi import APIRouter, Depends

from ..db import get_db
from ..deps import get_current_user
from ..services.channels import public_channel

router = APIRouter(prefix="/api/partners", tags=["partners"])


@router.get("")
async def partners(user: dict = Depends(get_current_user)):
    db = get_db()
    me = user["_id"]
    rows = await db.requests.find({
        "status": "accepted", "campaign_status": "completed",
        "$or": [{"sender_id": me}, {"target_owner_id": me}],
    }).sort("ended_at", -1).limit(300).to_list(300)

    found: dict = {}
    for r in rows:
        sent = r["sender_id"] == me
        pid = r["target_channel_id"] if sent else r["sender_channel_id"]
        mine = r["sender_channel_id"] if sent else r["target_channel_id"]
        p = found.setdefault(pid, {"count": 0, "last_at": r["ended_at"], "my_channel_id": mine})
        p["count"] += 1

    chans = {c["_id"]: c async for c in db.channels.find({"_id": {"$in": list(found)}, "status": "approved"})}
    my_ids = {c["_id"]: c async for c in db.channels.find({"owner_id": me, "status": "approved"})}
    out = []
    for pid, p in found.items():
        c = chans.get(pid)
        if not c or c["owner_id"] == me:
            continue
        # Only suggest re-promotion from a channel of mine that is in the same niche
        mine = my_ids.get(p["my_channel_id"])
        if not mine or mine.get("niche") != c.get("niche"):
            mine = next((m for m in my_ids.values() if m.get("niche") == c.get("niche")), None)
        out.append({
            "channel": public_channel(c), "count": p["count"], "last_at": p["last_at"],
            "my_channel_id": str(mine["_id"]) if mine else None,
        })
    return out
