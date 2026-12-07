from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from .config import get_settings

_client: AsyncIOMotorClient | None = None


def get_db() -> AsyncIOMotorDatabase:
    if _client is None:
        raise RuntimeError("Database not initialised")
    return _client[get_settings().mongo_db]


async def init_db() -> None:
    global _client
    _client = AsyncIOMotorClient(get_settings().mongo_uri, tz_aware=True)
    db = get_db()
    await db.users.create_index("access_until")
    # Idempotency key makes every coin movement safe to retry.
    await db.ledger.create_index("idem", unique=True, sparse=True)
    await db.ledger.create_index([("user_id", 1), ("created_at", -1)])
    await db.channels.create_index("owner_id")
    await db.channels.create_index([("status", 1), ("niche", 1)])
    await db.channels.create_index("tg_chat_id")
    # Only one verified owner per Telegram channel.
    await db.channels.create_index(
        "tg_chat_id", unique=True, partialFilterExpression={"verified": True}, name="verified_chat_unique"
    )
    await db.requests.create_index([("status", 1), ("start_at", 1)])
    await db.requests.create_index([("status", 1), ("campaign_status", 1), ("start_at", 1)])
    await db.requests.create_index([("status", 1), ("campaign_status", 1), ("end_at", 1)])
    await db.requests.create_index("sender_id")
    await db.requests.create_index("target_owner_id")
    await db.requests.create_index([("target_channel_id", 1), ("start_at", 1)])
    await db.requests.create_index([("sender_channel_id", 1), ("start_at", 1)])
    await db.broadcasts.create_index([("status", 1), ("send_at", 1)])


async def close_db() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
