import asyncio
import logging

from pymongo import ReturnDocument

from .. import telegram as tg
from ..errors import ServiceError
from ..utils import utcnow

log = logging.getLogger("cpgram.broadcast")
_tasks: set[asyncio.Task] = set()


def _markup(b: dict):
    if b.get("cta_text") and b.get("cta_url"):
        return {"inline_keyboard": [[{"text": b["cta_text"], "url": b["cta_url"]}]]}
    return None


async def send_one(chat_id: int, b: dict) -> None:
    markup = _markup(b)
    if b.get("image_url"):
        await tg.send_photo(chat_id, b["image_url"], caption=b["text"], reply_markup=markup, parse_mode="HTML")
    else:
        await tg.send_message(chat_id, b["text"], reply_markup=markup)


def validate(b: dict) -> None:
    text = (b.get("text") or "").strip()
    if not text:
        raise ServiceError("Write the message text.", 422)
    limit = 1024 if b.get("image_url") else 4096
    if len(text) > limit:
        raise ServiceError(f"Text is too long ({len(text)}/{limit}).", 422)
    if bool(b.get("cta_text")) != bool(b.get("cta_url")):
        raise ServiceError("Add both a button label and a button link, or neither.", 422)
    if b.get("cta_url") and not b["cta_url"].startswith("https://"):
        raise ServiceError("The button link must start with https://", 422)


async def _deliver(db, b: dict) -> None:
    sent = failed = 0
    async for u in db.users.find({}, {"_id": 1}):
        for attempt in range(2):
            try:
                await send_one(u["_id"], b)
                sent += 1
                break
            except tg.TelegramError as e:
                if e.code == 429 and attempt == 0:
                    await asyncio.sleep((e.retry_after or 1) + 1)
                    continue
                failed += 1
                break
        await asyncio.sleep(0.05)  # stay well under Telegram's rate limit
    await db.broadcasts.update_one(
        {"_id": b["_id"]}, {"$set": {"status": "done", "sent": sent, "failed": failed, "finished_at": utcnow()}}
    )


async def run_due(db) -> None:
    async for b in db.broadcasts.find({"status": "pending", "send_at": {"$lte": utcnow()}}).limit(5):
        claimed = await db.broadcasts.find_one_and_update(
            {"_id": b["_id"], "status": "pending"}, {"$set": {"status": "sending"}},
            return_document=ReturnDocument.AFTER,
        )
        if claimed:
            task = asyncio.create_task(_deliver(db, claimed))
            _tasks.add(task)
            task.add_done_callback(_tasks.discard)
