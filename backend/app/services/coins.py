"""Coin ledger.

Every movement writes a ledger row with an idempotency key (kind:ref:user_id)
BEFORE touching the balance, so retries and double taps cannot double-credit.
Debits are guarded so a balance can never go negative.
"""
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError


class InsufficientCoins(Exception):
    pass


async def _apply(
    db: AsyncIOMotorDatabase,
    user_id: int,
    delta: int,
    kind: str,
    ref: str | None,
    meta: dict | None,
) -> bool:
    entry = {
        "user_id": user_id,
        "delta": delta,
        "kind": kind,
        "ref": ref,
        "meta": meta or {},
        "created_at": datetime.now(timezone.utc),
    }
    if ref is not None:
        entry["idem"] = f"{kind}:{ref}:{user_id}"
    try:
        res = await db.ledger.insert_one(entry)
    except DuplicateKeyError:
        return False  # already applied

    flt: dict = {"_id": user_id}
    if delta < 0:
        flt["coins"] = {"$gte": -delta}
    upd = await db.users.update_one(flt, {"$inc": {"coins": delta}})
    if upd.matched_count == 0:
        await db.ledger.delete_one({"_id": res.inserted_id})
        if delta < 0:
            raise InsufficientCoins()
        raise LookupError("User not found")
    return True


async def credit(db, user_id: int, amount: int, kind: str, ref: str | None = None, meta: dict | None = None) -> bool:
    """Returns False if this (kind, ref) was already applied."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    return await _apply(db, user_id, amount, kind, ref, meta)


async def debit(db, user_id: int, amount: int, kind: str, ref: str | None = None, meta: dict | None = None) -> bool:
    """Raises InsufficientCoins if the balance is too low."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    return await _apply(db, user_id, -amount, kind, ref, meta)
