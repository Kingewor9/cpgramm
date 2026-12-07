import html
import logging

from .. import telegram as tg
from ..config import get_settings

log = logging.getLogger("cpgram.notify")


def esc(value) -> str:
    return html.escape(str(value or ""))


async def notify(user_id: int, text: str, path: str | None = None, button: str = "Open app") -> bool:
    """Send a bot message to a user, with an optional button that opens the mini app at `path`."""
    markup = None
    if path is not None:
        base = get_settings().webapp_url.rstrip("/")
        markup = tg.web_app_button(button, f"{base}/#/{path}")
    try:
        await tg.send_message(user_id, text, reply_markup=markup)
        return True
    except tg.TelegramError as e:
        if markup is not None:
            try:  # e.g. local http URL is rejected for web_app buttons
                await tg.send_message(user_id, text)
                return True
            except tg.TelegramError:
                pass
        log.warning("notify %s failed: %s", user_id, e)
        return False
