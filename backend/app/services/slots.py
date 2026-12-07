from datetime import datetime, timedelta, timezone

ACTIVE = ("pending", "accepted")


def _involving(cid) -> dict:
    # A channel's day is used by promos it RECEIVES (pending or accepted)
    # and by promos it HOSTS as a sender (accepted only).
    return {
        "$or": [
            {"target_channel_id": cid, "status": {"$in": list(ACTIVE)}},
            {"sender_channel_id": cid, "status": "accepted"},
        ]
    }


def day_bounds(day: str) -> tuple[datetime, datetime]:
    start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


async def slots_used(db, cid, day_start: datetime, day_end: datetime, exclude=None) -> int:
    conds = [_involving(cid), {"start_at": {"$gte": day_start, "$lt": day_end}}]
    if exclude is not None:
        conds.append({"_id": {"$ne": exclude}})
    return await db.requests.count_documents({"$and": conds})


async def has_overlap(db, cid, start: datetime, end: datetime, exclude=None) -> bool:
    conds = [_involving(cid), {"start_at": {"$lt": end}}, {"end_at": {"$gt": start}}]
    if exclude is not None:
        conds.append({"_id": {"$ne": exclude}})
    return await db.requests.count_documents({"$and": conds}) > 0


async def day_counts(db, cid, first: datetime, last: datetime) -> dict[str, int]:
    counts: dict[str, int] = {}
    q = {"$and": [_involving(cid), {"start_at": {"$gte": first, "$lt": last}}]}
    async for r in db.requests.find(q, {"start_at": 1}):
        key = r["start_at"].strftime("%Y-%m-%d")
        counts[key] = counts.get(key, 0) + 1
    return counts
