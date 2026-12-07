import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import channel_stats as cs
from app import telegram as tg
from app.routers import channels as channel_router
from app.routers.channels import PromoIn
from app.services.channels import parse_channel_ref
from app.errors import ServiceError
from app.validators import validate_promo_link


def test_parse_count():
    assert cs.parse_count("1.2K") == 1200
    assert cs.parse_count("3M") == 3_000_000
    assert cs.parse_count("845") == 845


def _post(hours_ago, views):
    t = (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()
    return (f'<div class="tgme_widget_message_wrap"><span class="tgme_widget_message_views">{views}</span>'
            f'<a><time datetime="{t}" class="time"></time></a></div>')


def test_avg_views_24h():
    html = "<html>" + _post(2, "1.0K") + _post(5, "2.0K") + _post(40, "9K") + "</html>"
    avg, basis = cs.average_views(cs.parse_posts(html))
    assert (avg, basis) == (1500, "24h")


def test_avg_falls_back_when_quiet():
    html = _post(30, "1K") + _post(50, "3K")
    avg, basis = cs.average_views(cs.parse_posts(html))
    assert basis == "last5" and avg == 2000


def test_subscribers():
    html = '<span class="counter_value">12.5K</span> <span class="counter_type">subscribers</span>'
    assert cs.parse_subscribers(html) == 12500


def test_channel_ref():
    assert parse_channel_ref("https://t.me/FootyRiddles") == "@FootyRiddles"
    assert parse_channel_ref("@footy_news") == "@footy_news"
    assert parse_channel_ref("-1001234567890") == -1001234567890
    assert parse_channel_ref("1234567890") == -1001234567890
    with pytest.raises(ServiceError):
        parse_channel_ref("hi")


def test_promo_links():
    assert validate_promo_link("https://t.me/footy_news/45", is_private=False, username="footy_news")
    with pytest.raises(ValueError):
        validate_promo_link("https://t.me/other_chan", is_private=False, username="footy_news")
    assert validate_promo_link("https://t.me/+AbCdEfGh1234", is_private=True, username=None)
    with pytest.raises(ValueError):
        validate_promo_link("https://t.me/footy_news", is_private=True, username=None)


def test_promo_includes_linked_watermark(monkeypatch):
    async def go():
        send_photo = AsyncMock(return_value={"message_id": 42})
        monkeypatch.setattr(tg, "get_settings", lambda: SimpleNamespace(
            mini_app_url="https://t.me/cpgramm_bot/app", webapp_url="https://cpgram.example",
        ))
        monkeypatch.setattr(tg, "send_photo", send_photo)
        message_id = await tg.send_promo(-100123, {
            "cta": "Join", "link": "https://t.me/channel", "image_url": "https://example.com/image.jpg",
            "text": "Promo text",
        })

        assert message_id == 42
        assert send_photo.await_args.kwargs["caption"] == (
            'Promo text\n\n<a href="https://t.me/cpgramm_bot/app">Powered by CP Gram</a>'
        )
        assert send_photo.await_args.kwargs["parse_mode"] == "HTML"
        markup = send_photo.await_args.kwargs["reply_markup"]
        assert markup["inline_keyboard"] == [[{"text": "Join", "url": "https://t.me/channel"}]]

    asyncio.run(go())


def test_promo_requires_mini_app_url_without_webapp_fallback(monkeypatch):
    async def go():
        send_photo = AsyncMock()
        monkeypatch.setattr(tg, "get_settings", lambda: SimpleNamespace(mini_app_url="", webapp_url="https://cpgram.example"))
        monkeypatch.setattr(tg, "send_photo", send_photo)
        with pytest.raises(ValueError, match="MINI_APP_URL"):
            await tg.send_promo(-100123, {
                "cta": "Join", "link": "https://t.me/channel", "image_url": "https://example.com/image.jpg",
                "text": "Promo text",
            })
        send_photo.assert_not_awaited()

    asyncio.run(go())


def test_preview_sends_label_and_promo_to_user(monkeypatch):
    async def go():
        send_message = AsyncMock()
        send_promo = AsyncMock()
        channel = {"is_private": False, "username": "my_channel"}
        monkeypatch.setattr(channel_router, "get_db", lambda: object())
        monkeypatch.setattr(channel_router, "own_channel", AsyncMock(return_value=channel))
        monkeypatch.setattr(channel_router.tg, "send_message", send_message)
        monkeypatch.setattr(channel_router.tg, "send_promo", send_promo)

        result = await channel_router.preview_promo(
            "channel-id",
            PromoIn(image_url="https://example.com/image.jpg", text="Promo text",
                    link="https://t.me/my_channel", cta="Join"),
            {"_id": 123},
        )

        assert result == {"ok": True}
        send_message.assert_awaited_once_with(
            123, "👀 <b>Promo preview</b>\nThis is how your promo will appear:"
        )
        assert send_promo.await_args.args[0] == 123
        assert send_promo.await_args.args[1]["text"] == "Promo text"

    asyncio.run(go())
