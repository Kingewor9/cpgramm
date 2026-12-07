import html
import logging

import httpx

from .config import get_settings

log = logging.getLogger("cpgram.telegram")


class TelegramError(Exception):
    def __init__(self, method: str, description: str, code: int | None = None, retry_after: int | None = None):
        super().__init__(f"{method}: {description}")
        self.method, self.description, self.code, self.retry_after = method, description, code, retry_after


_client: httpx.AsyncClient | None = None
_bot_id: int | None = None


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=25)
    return _client


async def aclose() -> None:
    global _client
    if _client:
        await _client.aclose()
        _client = None


async def call(method: str, **params):
    url = f"https://api.telegram.org/bot{get_settings().bot_token}/{method}"
    r = await _http().post(url, json={k: v for k, v in params.items() if v is not None})
    try:
        data = r.json()
    except ValueError:
        raise TelegramError(method, f"bad response {r.status_code}")
    if not data.get("ok"):
        raise TelegramError(
            method, data.get("description", "unknown"), data.get("error_code"),
            (data.get("parameters") or {}).get("retry_after"),
        )
    return data["result"]


async def get_chat(chat_id):
    return await call("getChat", chat_id=chat_id)


async def get_member_count(chat_id) -> int:
    return await call("getChatMemberCount", chat_id=chat_id)


async def get_chat_member(chat_id, user_id):
    return await call("getChatMember", chat_id=chat_id, user_id=user_id)


async def bot_id() -> int:
    global _bot_id
    if _bot_id is None:
        _bot_id = (await call("getMe"))["id"]
    return _bot_id


async def bot_admin_check(chat_id) -> tuple[bool, str]:
    """Is the bot an admin that can post and delete in this channel?"""
    try:
        m = await get_chat_member(chat_id, await bot_id())
    except TelegramError:
        return False, "The bot is not in this channel yet."
    if m.get("status") != "administrator":
        return False, "Add the bot to the channel as an administrator."
    if not m.get("can_post_messages"):
        return False, "Turn on 'Post messages' for the bot."
    if not m.get("can_delete_messages"):
        return False, "Turn on 'Delete messages' for the bot."
    return True, ""


def web_app_button(text: str, url: str) -> dict:
    return {"inline_keyboard": [[{"text": text, "web_app": {"url": url}}]]}


async def send_message(chat_id, text: str, reply_markup=None, parse_mode: str | None = "HTML"):
    return await call(
        "sendMessage", chat_id=chat_id, text=text, parse_mode=parse_mode, reply_markup=reply_markup,
        link_preview_options={"is_disabled": True},
    )


async def send_photo(chat_id, photo: str, caption: str | None = None, reply_markup=None, parse_mode: str | None = None):
    return await call(
        "sendPhoto", chat_id=chat_id, photo=photo, caption=caption, parse_mode=parse_mode, reply_markup=reply_markup
    )


async def send_promo(chat_id, promo: dict) -> int:
    """Post a promo (image, text, CTA button) to a channel. Returns the message id."""
    settings = get_settings()
    watermark_url = settings.mini_app_url.strip()
    if not watermark_url:
        raise ValueError("MINI_APP_URL must be configured before sending promos.")
    footer = f'\n\n<a href="{html.escape(watermark_url, quote=True)}">Powered by CP Gram</a>'
    text = f"{html.escape(promo['text'][:1000])}{footer}"
    markup = {"inline_keyboard": [[{"text": promo["cta"], "url": promo["link"]}]]}
    try:
        msg = await send_photo(
            chat_id, promo["image_url"], caption=text, reply_markup=markup, parse_mode="HTML"
        )
    except TelegramError as e:
        d = e.description.lower()
        if e.code == 400 and ("photo" in d or "wrong file" in d or "failed to get" in d):
            msg = await send_message(chat_id, text, reply_markup=markup)
        else:
            raise
    return msg["message_id"]


async def delete_message(chat_id, message_id: int):
    return await call("deleteMessage", chat_id=chat_id, message_id=message_id)


async def create_invoice_link(title: str, description: str, payload: str, stars: int) -> str:
    return await call(
        "createInvoiceLink", title=title, description=description, payload=payload,
        currency="XTR", prices=[{"label": title, "amount": stars}],
    )


async def answer_pre_checkout(query_id: str, ok: bool, error: str | None = None):
    return await call("answerPreCheckoutQuery", pre_checkout_query_id=query_id, ok=ok, error_message=error)


async def set_webhook(url: str, secret: str):
    return await call(
        "setWebhook", url=url, secret_token=secret,
        allowed_updates=["message", "pre_checkout_query", "my_chat_member"],
    )


async def fetch_file(file_id: str) -> tuple[bytes, str]:
    f = await call("getFile", file_id=file_id)
    url = f"https://api.telegram.org/file/bot{get_settings().bot_token}/{f['file_path']}"
    r = await _http().get(url)
    r.raise_for_status()
    return r.content, r.headers.get("content-type", "image/jpeg")
