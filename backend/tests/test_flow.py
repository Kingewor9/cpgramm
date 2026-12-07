"""End-to-end promo lifecycle against an in-memory Mongo (no network)."""
import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from mongomock_motor import AsyncMongoMockClient

from app import telegram as tg
from app.errors import ServiceError
from app.services import campaigns, coins, notify, users
from app.services import requests as svc
from app.utils import utcnow


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(notify, "notify", AsyncMock(return_value=True))
    monkeypatch.setattr(tg, "bot_admin_check", AsyncMock(return_value=(True, "")))
    monkeypatch.setattr(tg, "send_promo", AsyncMock(side_effect=[101, 102]))
    monkeypatch.setattr(tg, "delete_message", AsyncMock())
    return AsyncMongoMockClient(tz_aware=True)["t"]


async def seed(db):
    await db.ledger.create_index("idem", unique=True, sparse=True)
    s = await users.get_or_create(db, {"id": 1, "first_name": "Sender"})
    t = await users.get_or_create(db, {"id": 2, "first_name": "Target"})
    promo = lambda i: {"id": f"p{i}", "image_url": "https://x/y.png", "text": "hi", "link": "https://t.me/aaaa", "cta": "Join"}
    base = {"status": "approved", "bot_active": True, "verified": True, "niche": "Tech", "is_private": False,
            "days": list(range(7)), "times": [f"{h:02d}:00" for h in range(24)], "hours": [1, 2], "max_slots": 1}
    a = await db.channels.insert_one({**base, "owner_id": 1, "title": "A", "tg_chat_id": -1001, "promos": [promo(1)]})
    b = await db.channels.insert_one({**base, "owner_id": 2, "title": "B", "tg_chat_id": -1002, "promos": [promo(2)]})
    return s, t, str(a.inserted_id), str(b.inserted_id)


def slot():
    at = (utcnow() + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    return at.strftime("%Y-%m-%d"), at.strftime("%H:%M")


def test_ledger_idempotent_and_guarded(env):
    async def go():
        db = env
        u, *_ = await seed(db)
        assert await coins.credit(db, 1, 100, "x", ref="r1") is True
        assert await coins.credit(db, 1, 100, "x", ref="r1") is False  # retry is a no-op
        assert (await db.users.find_one({"_id": 1}))["coins"] == 5100
        with pytest.raises(coins.InsufficientCoins):
            await coins.debit(db, 1, 10**6, "y", ref="r2")
        assert (await db.users.find_one({"_id": 1}))["coins"] == 5100
    run(go())


def test_full_lifecycle(env):
    async def go():
        db = env
        s, t, a, b = await seed(db)
        date, time = slot()
        r = await svc.create_request(db, s, from_channel_id=a, target_channel_id=b, promo_id="p1",
                                     date=date, time=time, hours=2)
        assert (await db.users.find_one({"_id": 1}))["coins"] == 5000 - 2000  # only sender pays

        # slot is now taken (max_slots = 1)
        with pytest.raises(ServiceError):
            await svc.create_request(db, s, from_channel_id=a, target_channel_id=b, promo_id="p1",
                                     date=date, time=time, hours=1)

        await svc.accept_request(db, t, r["_id"], "p2")
        assert (await db.users.find_one({"_id": 2}))["coins"] == 5000  # paid only after successful completion

        # time travel: start now
        await db.requests.update_one({"_id": r["_id"]}, {"$set": {
            "start_at": utcnow() - timedelta(minutes=1), "end_at": utcnow() + timedelta(hours=2)}})
        await campaigns.start_due(db)
        doc = await db.requests.find_one({"_id": r["_id"]})
        assert doc["campaign_status"] == "active" and len(doc["posts"]) == 2

        await db.requests.update_one({"_id": r["_id"]}, {"$set": {"end_at": utcnow() - timedelta(seconds=1)}})
        await campaigns.end_due(db)
        doc = await db.requests.find_one({"_id": r["_id"]})
        assert doc["campaign_status"] == "completed"
        assert (await db.users.find_one({"_id": 1}))["coins"] == 3000 + 250
        assert (await db.users.find_one({"_id": 2}))["coins"] == 7000 + 250

        await campaigns.end_due(db)  # running again must not pay twice
        assert (await db.users.find_one({"_id": 1}))["coins"] == 3250
    run(go())


def test_decline_refunds(env):
    async def go():
        db = env
        s, t, a, b = await seed(db)
        date, time = slot()
        r = await svc.create_request(db, s, from_channel_id=a, target_channel_id=b, promo_id="p1",
                                     date=date, time=time, hours=1)
        await svc.decline_request(db, t, r["_id"], "Not a fit")
        assert (await db.users.find_one({"_id": 1}))["coins"] == 5000
        with pytest.raises(ServiceError):
            await svc.decline_request(db, t, r["_id"], "again")  # already answered
    run(go())


def test_failed_campaign_refunds_sender_without_paying_host(env):
    async def go():
        db = env
        s, t, a, b = await seed(db)
        date, time = slot()
        r = await svc.create_request(db, s, from_channel_id=a, target_channel_id=b, promo_id="p1",
                                     date=date, time=time, hours=1)
        await svc.accept_request(db, t, r["_id"], "p2")
        await db.requests.update_one({"_id": r["_id"]}, {"$set": {"start_at": utcnow() - timedelta(minutes=1)}})
        tg.send_promo.side_effect = [101, tg.TelegramError("sendPhoto", "failed")]

        await campaigns.start_due(db)

        doc = await db.requests.find_one({"_id": r["_id"]})
        assert doc["campaign_status"] == "failed"
        assert (await db.users.find_one({"_id": 1}))["coins"] == 5000
        assert (await db.users.find_one({"_id": 2}))["coins"] == 5000
    run(go())


def test_expiry_refunds(env):
    async def go():
        db = env
        s, t, a, b = await seed(db)
        date, time = slot()
        r = await svc.create_request(db, s, from_channel_id=a, target_channel_id=b, promo_id="p1",
                                     date=date, time=time, hours=1)
        await db.requests.update_one({"_id": r["_id"]}, {"$set": {"start_at": utcnow() + timedelta(minutes=2)}})
        assert await svc.expire_pending(db) == 1
        assert (await db.users.find_one({"_id": 1}))["coins"] == 5000
    run(go())


def test_validation(env):
    async def go():
        db = env
        s, t, a, b = await seed(db)
        date, time = slot()
        for bad in (dict(hours=6), dict(time="03:30"), dict(promo_id="nope")):
            kw = dict(from_channel_id=a, target_channel_id=b, promo_id="p1", date=date, time=time, hours=1) | bad
            with pytest.raises(ServiceError):
                await svc.create_request(db, s, **kw)
        # cannot send to a different niche
        await db.channels.update_one({"title": "B"}, {"$set": {"niche": "Crypto"}})
        with pytest.raises(ServiceError):
            await svc.create_request(db, s, from_channel_id=a, target_channel_id=b, promo_id="p1",
                                     date=date, time=time, hours=1)
    run(go())
