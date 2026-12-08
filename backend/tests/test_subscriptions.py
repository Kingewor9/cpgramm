"""Tests for subscription plans, Telegram Stars payments, and plan limits."""
import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from mongomock_motor import AsyncMongoMockClient

from app import economy
from app import telegram as tg
from app.errors import ServiceError
from app.routers import billing, channels as channel_router
from app.routers.channels import LookupIn, PromoIn, PromosIn
from app.services import notify, payments, users
from app.utils import utcnow


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(notify, "notify", AsyncMock(return_value=True))
    client = AsyncMongoMockClient(tz_aware=True)
    database = client["test_subs"]
    run(database.ledger.create_index("idem", unique=True, sparse=True))
    return database


def _promo(i: int, username: str = "chan_1") -> PromoIn:
    return PromoIn(
        image_url="https://example.com/banner.jpg",
        text=f"Promo {i}",
        link=f"https://t.me/{username}",
        cta="Join",
    )


def test_plan_definitions():
    assert economy.PLANS["free"]["stars"] == 0
    assert economy.PLANS["free"]["max_channels"] == 1
    assert economy.PLANS["free"]["max_promos"] == 1
    assert economy.PLANS["free"]["coins_bonus"] == 5000
    assert economy.PLANS["free"]["one_time_bonus"] is True

    assert economy.PLANS["starter"]["stars"] == 350
    assert economy.PLANS["starter"]["max_channels"] == 2
    assert economy.PLANS["starter"]["max_promos"] == 3
    assert economy.PLANS["starter"]["coins_bonus"] == 10000

    assert economy.PLANS["pro"]["stars"] == 750
    assert economy.PLANS["pro"]["max_channels"] == 5
    assert economy.PLANS["pro"]["max_promos"] == 5
    assert economy.PLANS["pro"]["coins_bonus"] == 50000

    assert economy.PLANS["agency"]["stars"] == 1500
    assert economy.PLANS["agency"]["max_channels"] == 10
    assert economy.PLANS["agency"]["max_promos"] == 5
    assert economy.PLANS["agency"]["coins_bonus"] == 100000


def test_new_user_starts_on_free_tier_with_one_time_bonus(db):
    async def go():
        u = await users.get_or_create(db, {"id": 10, "first_name": "Alice"})
        assert u["coins"] == 5000
        assert "trial_ends_at" not in u
        state = users.subscription_state(u)
        assert state["plan"] == "free"
        assert state["plan_name"] == "Free Tier"
        assert state["is_paid"] is False
        assert state["ends_at"] is None
        assert state["days_left"] is None
        assert state["max_channels"] == 1
        assert state["max_promos"] == 1

        # Returning user does not get the 5,000 bonus a second time
        u2 = await users.get_or_create(db, {"id": 10, "first_name": "Alice"})
        assert u2["coins"] == 5000

    run(go())


def test_stars_payments_renewals_upgrades_and_expiry(db):
    async def go():
        await users.get_or_create(db, {"id": 20, "first_name": "Bob"})

        # Pre-checkout validation
        assert await payments.validate_pre_checkout("sub:20:starter", 20, 350) is None
        assert await payments.validate_pre_checkout("sub:20:starter", 20, 250) is not None
        assert await payments.validate_pre_checkout("sub:20:starter", 99, 350) is not None

        # Subscribe to Starter (350 stars -> +10,000 coins)
        await payments.process_successful_payment(db, 20, {
            "telegram_payment_charge_id": "chg-1",
            "invoice_payload": "sub:20:starter",
            "total_amount": 350,
        })
        u = await db.users.find_one({"_id": 20})
        assert u["coins"] == 5000 + 10000
        s = users.subscription_state(u)
        assert s["plan"] == "starter"
        assert s["is_paid"] is True
        assert s["days_left"] == 30
        assert s["max_channels"] == 2
        assert s["max_promos"] == 3

        # Duplicate charge webhook must be ignored (idempotent)
        await payments.process_successful_payment(db, 20, {
            "telegram_payment_charge_id": "chg-1",
            "invoice_payload": "sub:20:starter",
            "total_amount": 350,
        })
        assert (await db.users.find_one({"_id": 20}))["coins"] == 15000

        # Renew Starter (350 stars -> +30 more days and +10,000 coins again)
        await payments.process_successful_payment(db, 20, {
            "telegram_payment_charge_id": "chg-2",
            "invoice_payload": "sub:20:starter",
            "total_amount": 350,
        })
        u = await db.users.find_one({"_id": 20})
        assert u["coins"] == 25000
        assert users.subscription_state(u)["days_left"] == 60

        # Upgrade to Pro (750 stars -> +50,000 coins, 5 channels, 5 promos)
        await payments.process_successful_payment(db, 20, {
            "telegram_payment_charge_id": "chg-3",
            "invoice_payload": "sub:20:pro",
            "total_amount": 750,
        })
        u = await db.users.find_one({"_id": 20})
        assert u["coins"] == 75000
        s = users.subscription_state(u)
        assert s["plan"] == "pro"
        assert s["max_channels"] == 5
        assert s["max_promos"] == 5
        assert s["days_left"] == 90

        # Cannot downgrade while Pro is active
        assert users.can_subscribe_to(u, "starter") is not None
        assert users.can_subscribe_to(u, "pro") is None
        assert users.can_subscribe_to(u, "agency") is None

        # Upgrade to Agency (1,500 stars -> +100,000 coins, 10 channels, 5 promos)
        await payments.process_successful_payment(db, 20, {
            "telegram_payment_charge_id": "chg-4",
            "invoice_payload": "sub:20:agency",
            "total_amount": 1500,
        })
        u = await db.users.find_one({"_id": 20})
        assert u["coins"] == 175000
        s = users.subscription_state(u)
        assert s["plan"] == "agency"
        assert s["max_channels"] == 10
        assert s["max_promos"] == 5

        # Once expired, user falls back to Free Tier without trial lockouts
        await db.users.update_one({"_id": 20}, {"$set": {"plan_ends_at": utcnow() - timedelta(minutes=1)}})
        u = await db.users.find_one({"_id": 20})
        s = users.subscription_state(u)
        assert s["plan"] == "free"
        assert s["is_paid"] is False
        assert s["days_left"] is None
        assert s["max_channels"] == 1
        assert s["max_promos"] == 1
        assert users.can_subscribe_to(u, "starter") is None

    run(go())


def test_subscription_invoice_endpoint(db, monkeypatch):
    async def go():
        create_invoice = AsyncMock(return_value="https://t.me/$invoice")
        monkeypatch.setattr(tg, "create_invoice_link", create_invoice)
        u = await users.get_or_create(db, {"id": 30, "first_name": "Cara"})

        res = await billing.subscription_invoice(billing.SubscriptionInvoiceIn(plan="pro"), u)
        assert res == {"link": "https://t.me/$invoice", "plan": "pro", "stars": 750}
        assert create_invoice.await_args.args[2] == "sub:30:pro"
        assert create_invoice.await_args.args[3] == 750

        await payments.process_successful_payment(db, 30, {
            "telegram_payment_charge_id": "chg-pro",
            "invoice_payload": "sub:30:pro",
            "total_amount": 750,
        })
        u = await db.users.find_one({"_id": 30})
        with pytest.raises(ServiceError):
            await billing.subscription_invoice(billing.SubscriptionInvoiceIn(plan="starter"), u)

    run(go())


def test_channel_and_promo_limits_enforced(db, monkeypatch):
    async def go():
        monkeypatch.setattr(channel_router, "get_db", lambda: db)
        counter = {"n": 0}

        async def fake_fetch(query: str):
            counter["n"] += 1
            n = counter["n"]
            return {
                "tg_chat_id": -10000 - n,
                "title": f"Chan {n}",
                "username": f"chan_{n}",
                "is_private": False,
                "photo_file_id": None,
                "subscribers": 1000,
                "avg_views_24h": 200,
                "views_basis": "24h",
            }

        monkeypatch.setattr(channel_router.ch, "fetch_channel_details", fake_fetch)

        u = await users.get_or_create(db, {"id": 40, "first_name": "Dan"})

        # Free Tier: 1 channel, 1 promo
        c1 = await channel_router.add_channel(LookupIn(query="@chan_1"), u)
        with pytest.raises(ServiceError, match="Free Tier"):
            await channel_router.add_channel(LookupIn(query="@chan_2"), u)

        await channel_router.save_promos(c1["id"], PromosIn(promos=[_promo(1)]), u)
        with pytest.raises(ServiceError, match="Free Tier"):
            await channel_router.save_promos(c1["id"], PromosIn(promos=[_promo(1), _promo(2)]), u)

        # Upgrade to Starter: 2 channels, 3 promos each
        await users.activate_plan(db, 40, "starter")
        u = await db.users.find_one({"_id": 40})
        await channel_router.add_channel(LookupIn(query="@chan_2"), u)
        with pytest.raises(ServiceError, match="Starter"):
            await channel_router.add_channel(LookupIn(query="@chan_3"), u)

        await channel_router.save_promos(c1["id"], PromosIn(promos=[_promo(1), _promo(2), _promo(3)]), u)
        with pytest.raises(ServiceError, match="Starter"):
            await channel_router.save_promos(c1["id"], PromosIn(promos=[_promo(i) for i in range(1, 5)]), u)

        # Upgrade to Pro: 5 channels, 5 promos each
        await users.activate_plan(db, 40, "pro")
        u = await db.users.find_one({"_id": 40})
        for idx in range(3, 6):
            await channel_router.add_channel(LookupIn(query=f"@chan_{idx}"), u)
        with pytest.raises(ServiceError, match="Pro"):
            await channel_router.add_channel(LookupIn(query="@chan_6"), u)

        await channel_router.save_promos(c1["id"], PromosIn(promos=[_promo(i) for i in range(1, 6)]), u)

        # Upgrade to Agency: 10 channels, 5 promos each
        await users.activate_plan(db, 40, "agency")
        u = await db.users.find_one({"_id": 40})
        for idx in range(6, 11):
            await channel_router.add_channel(LookupIn(query=f"@chan_{idx}"), u)
        with pytest.raises(ServiceError, match="Agency"):
            await channel_router.add_channel(LookupIn(query="@chan_11"), u)

    run(go())


def test_free_tier_can_send_promos_without_trial(db, monkeypatch):
    from app.services import requests as req_svc
    monkeypatch.setattr(tg, "bot_admin_check", AsyncMock(return_value=(True, "")))

    async def go():
        s = await users.get_or_create(db, {"id": 50, "first_name": "FreeSender"})
        t = await users.get_or_create(db, {"id": 51, "first_name": "FreeTarget"})
        promo = lambda i: {"id": f"p{i}", "image_url": "https://x/y.png", "text": "hi", "link": "https://t.me/aaaa", "cta": "Join"}
        base = {"status": "approved", "bot_active": True, "verified": True, "niche": "Tech", "is_private": False,
                "days": list(range(7)), "times": [f"{h:02d}:00" for h in range(24)], "hours": [1], "max_slots": 1}
        a = await db.channels.insert_one({**base, "owner_id": 50, "title": "A", "tg_chat_id": -2001, "promos": [promo(1)]})
        b = await db.channels.insert_one({**base, "owner_id": 51, "title": "B", "tg_chat_id": -2002, "promos": [promo(2)]})
        at = (utcnow() + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
        doc = await req_svc.create_request(
            db, s, from_channel_id=str(a.inserted_id), target_channel_id=str(b.inserted_id),
            promo_id="p1", date=at.strftime("%Y-%m-%d"), time=at.strftime("%H:%M"), hours=1,
        )
        assert doc["status"] == "pending"

    run(go())
