import logging

from pymongo.errors import DuplicateKeyError

from .. import economy
from ..utils import utcnow
from . import coins, notify
from .users import extend_subscription

log = logging.getLogger("cpgram.payments")


def expected_stars(payload: str) -> int | None:
    parts = payload.split(":")
    try:
        if parts[0] == "coins":
            return economy.stars_for_coins(int(parts[2]) * economy.COIN_PACK_UNIT)
        if parts[0] == "sub":
            return economy.SUBSCRIPTION_PRICE_STARS
    except (IndexError, ValueError):
        pass
    return None


async def validate_pre_checkout(payload: str, from_id: int, total: int) -> str | None:
    """Returns an error message, or None if the payment can go ahead."""
    parts = payload.split(":")
    if len(parts) < 2 or not parts[1].isdigit() or int(parts[1]) != from_id:
        return "This invoice belongs to a different account."
    if expected_stars(payload) != total:
        return "The price changed. Please start the purchase again."
    return None


async def process_successful_payment(db, from_id: int, payment: dict) -> None:
    charge, payload, stars = payment["telegram_payment_charge_id"], payment["invoice_payload"], payment["total_amount"]
    parts = payload.split(":")
    if len(parts) < 2 or int(parts[1]) != from_id or expected_stars(payload) != stars:
        log.error("rejected payment %s payload=%s", charge, payload)
        return
    kind = parts[0]
    try:  # the charge id is the idempotency key
        await db.payments.insert_one(
            {"_id": charge, "user_id": from_id, "kind": kind, "stars": stars, "payload": payload, "created_at": utcnow()}
        )
    except DuplicateKeyError:
        return

    if kind == "coins":
        amount = int(parts[2]) * economy.COIN_PACK_UNIT
        await coins.credit(db, from_id, amount, "coin_purchase", ref=charge, meta={"stars": stars})
        await notify.notify(from_id, f"🪙 <b>Payment received</b>\n{amount:,} CP coins were added to your balance.", path="coins")
    elif kind == "sub":
        await extend_subscription(db, from_id)
        await coins.credit(db, from_id, economy.SUBSCRIPTION_COINS, "subscription_bonus", ref=charge)
        await notify.notify(
            from_id,
            f"⭐ <b>Subscription active</b>\nThanks! {economy.SUBSCRIPTION_COINS:,} CP coins were added for this month.",
            path="home",
        )
