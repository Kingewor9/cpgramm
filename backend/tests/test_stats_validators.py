from datetime import datetime, timedelta, timezone

import pytest

from app import channel_stats as cs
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
