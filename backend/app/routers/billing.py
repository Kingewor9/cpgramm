from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import economy
from .. import telegram as tg
from ..db import get_db
from ..deps import get_current_user
from ..errors import ServiceError

router = APIRouter(prefix="/api", tags=["billing"])


class CoinInvoiceIn(BaseModel):
    packs: int = Field(ge=1, le=100)  # 1 pack = 1,000 coins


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
async def subscription_invoice(user: dict = Depends(get_current_user)):
    try:
        link = await tg.create_invoice_link(
            "CP Gram monthly access",
            f"30 days of access plus {economy.SUBSCRIPTION_COINS:,} CP coins.",
            f"sub:{user['_id']}", economy.SUBSCRIPTION_PRICE_STARS,
        )
    except tg.TelegramError as e:
        raise ServiceError(f"Could not create the invoice: {e.description}", 502)
    return {"link": link, "stars": economy.SUBSCRIPTION_PRICE_STARS}
