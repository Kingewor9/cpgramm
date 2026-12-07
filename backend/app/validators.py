import re

_PUBLIC = re.compile(r"^https://t\.me/([A-Za-z][A-Za-z0-9_]{3,31})(/\d+)?/?$")
_PRIVATE = re.compile(r"^https://t\.me/(\+[\w-]{8,}|joinchat/[\w-]{8,})/?$")
_URL = re.compile(r"^https?://[^\s]+$")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def valid_time(value: str) -> bool:
    return bool(_TIME.match(value))


def validate_image_url(url: str) -> str:
    url = url.strip()
    if not _URL.match(url):
        raise ValueError("Image link must start with http:// or https://")
    return url


def validate_promo_link(link: str, *, is_private: bool, username: str | None) -> str:
    """Public channels: the channel link or a message link from that channel.
    Private channels: a private invite link."""
    link = link.strip()
    if is_private:
        if not _PRIVATE.match(link):
            raise ValueError("Private channels need a private invite link (t.me/+...)")
        return link
    m = _PUBLIC.match(link)
    if not m or not username or m.group(1).lower() != username.lower():
        raise ValueError(f"Link must be https://t.me/{username} or a message link from that channel")
    return link
