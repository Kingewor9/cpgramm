from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import economy
from .. import telegram as tg
from ..db import get_db
from ..deps import get_current_user
from ..errors import ServiceError
from ..services.users import can_subscribe_to

router = APIRouter(prefix="/api", tags=["billing"])


class CoinInvoiceIn(BaseModel):
    packs: int = Field(ge=1, le=100)  # 1 pack = 1,000 coins


class SubscriptionInvoiceIn(BaseModel):
    plan: Literal["starter", "pro", "agency"]


@router.get("/plans")
async def list_plans():
    return list(economy.PLANS.values())


@router.get("/coins/ledger")
async def ledger(user: dict = Depends(get_current_user)):
    rows = await get_db().ledger.find({"user_id": user["_id"]}).sort("created_at", -1).limit(50).to_list(50)
    return [{"id": str(r["_id"]), "delta": r["delta"], "kind": r["kind"], "created_at": r["created_at"],
             "meta": r.get("meta", {})} for r in rows]


@router.post("/coins/invoice")
async def coin_invoice(body: CoinInvoiceIn, user: dict = Depends(get_current_user)):
    coins = body.packs * economy.COIN_PACK_UNIT
    stars = economy.stars_for_coins(coins)
    try:
        link = await tg.create_invoice_link(
            f"{coins:,} CP coins", "CP coins pay for cross promotion requests.", f"coins:{user['_id']}:{body.packs}", stars
        )
    except tg.TelegramError as e:
        raise ServiceError(f"Could not create the invoice: {e.description}", 502)
    return {"link": link, "coins": coins, "stars": stars}


@router.post("/subscription/invoice")
async def subscription_invoice(body: SubscriptionInvoiceIn, user: dict = Depends(get_current_user)):
    err = can_subscribe_to(user, body.plan)
    if err:
        raise ServiceError(err, 409)
    plan = economy.get_plan(body.plan)
    try:
        link = await tg.create_invoice_link(
            f"CP Gram {plan['name']} Plan",
            f"30 days of {plan['name']} ({plan['max_channels']} channels, {plan['max_promos']} promos each) "
            f"plus {plan['coins_bonus']:,} CP coins.",
            f"sub:{user['_id']}:{plan['id']}",
            plan["stars"],
        )
    except tg.TelegramError as e:
        raise ServiceError(f"Could not create the invoice: {e.description}", 502)
    return {"link": link, "plan": plan["id"], "stars": plan["stars"]}
