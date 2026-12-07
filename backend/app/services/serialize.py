from .channels import public_channel


async def hydrate_requests(db, rows: list[dict], me: int) -> list[dict]:
    ids = {r["sender_channel_id"] for r in rows} | {r["target_channel_id"] for r in rows}
    chans = {c["_id"]: c async for c in db.channels.find({"_id": {"$in": list(ids)}})}
    out = []
    for r in rows:
        sent = r["sender_id"] == me
        mine = chans.get(r["sender_channel_id"] if sent else r["target_channel_id"])
        partner = chans.get(r["target_channel_id"] if sent else r["sender_channel_id"])
        item = {
            "id": str(r["_id"]),
            "direction": "sent" if sent else "received",
            "status": r["status"],
            "campaign_status": r.get("campaign_status"),
            "hours": r["hours"],
            "cost": r["cost"],
            "start_at": r["start_at"],
            "end_at": r["end_at"],
            "created_at": r["created_at"],
            "decline_reason": r.get("decline_reason"),
            # my_promo runs on the partner's channel; partner_promo runs on mine
            "my_promo": r["sender_promo"] if sent else r.get("target_promo"),
            "partner_promo": r.get("target_promo") if sent else r["sender_promo"],
            "my_channel": public_channel(mine),
            "partner_channel": public_channel(partner),
        }
        if not sent and r["status"] == "pending" and mine:
            item["my_promos"] = mine.get("promos", [])
        out.append(item)
    return out
