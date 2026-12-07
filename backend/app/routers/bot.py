import hmac
import logging

from fastapi import APIRouter, Header, HTTPException, Request

from .. import telegram as tg
from ..config import get_settings
from ..db import get_db
from ..services import notify, payments

log = logging.getLogger("cpgram.bot")
router = APIRouter(prefix="/bot", tags=["bot"])


async def _on_my_chat_member(db, m: dict) -> None:
    chat, new = m["chat"], m["new_chat_member"]
    if chat.get("type") != "channel" or new["user"].get("id") != await tg.bot_id():
        return
    is_admin = (new["status"] == "administrator" and new.get("can_post_messages") and new.get("can_delete_messages"))
    if is_admin:
        await db.channels.update_many({"tg_chat_id": chat["id"], "verified": True}, {"$set": {"bot_active": True}})
        async for c in db.channels.find({"tg_chat_id": chat["id"], "verified": False}):
            await notify.notify(c["owner_id"], f"🤖 The bot was added to <b>{notify.esc(chat.get('title'))}</b>. "
                                               "Open the app and tap Verify.", path=f"setup/{c['_id']}")
    else:
        async for c in db.channels.find({"tg_chat_id": chat["id"], "verified": True, "bot_active": True}):
            await db.channels.update_one({"_id": c["_id"]}, {"$set": {"bot_active": False}})
            await notify.notify(c["owner_id"], f"⚠️ The bot lost admin rights in <b>{notify.esc(c['title'])}</b>. "
                                               "Your channel is hidden from cross promotions until you fix it.",
                                path=f"setup/{c['_id']}")


async def handle_update(db, upd: dict) -> None:
    if "pre_checkout_query" in upd:
        q = upd["pre_checkout_query"]
        err = await payments.validate_pre_checkout(q["invoice_payload"], q["from"]["id"], q["total_amount"])
        await tg.answer_pre_checkout(q["id"], err is None, err)
    elif "message" in upd:
        msg = upd["message"]
        if "successful_payment" in msg:
            await payments.process_successful_payment(db, msg["from"]["id"], msg["successful_payment"])
        elif (msg.get("text") or "").startswith("/start") and msg["chat"].get("type") == "private":
            await tg.send_message(
                msg["chat"]["id"],
                "👋 <b>Welcome to CP Gram</b>\nGrow your channel by swapping promos with channels in your niche. "
                "Open the app to add your channel.",
                reply_markup=tg.web_app_button("Open CP Gram", get_settings().webapp_url),
            )
    elif "my_chat_member" in upd:
        await _on_my_chat_member(db, upd["my_chat_member"])


@router.post("/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")):
    if not hmac.compare_digest(x_telegram_bot_api_secret_token, get_settings().webhook_secret):
        raise HTTPException(403)
    try:
        await handle_update(get_db(), await request.json())
    except Exception:  # noqa: BLE001 - always answer 200 so Telegram does not retry forever
        log.exception("update failed")
    return {"ok": True}
