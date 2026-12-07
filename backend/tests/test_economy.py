import pytest

from app import economy


def test_prices():
    assert economy.price_for(1) == 1000
    assert economy.price_for(12) == 5000
    with pytest.raises(ValueError):
        economy.price_for(3)


def test_stars():
    assert economy.stars_for_coins(1000) == 250
    assert economy.stars_for_coins(5000) == 1250
    with pytest.raises(ValueError):
        economy.stars_for_coins(1500)
