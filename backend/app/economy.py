"""All pricing and economy rules live here so they are easy to change."""

# Cost the SENDER pays per request, keyed by promo duration in hours.
# NOTE: the 4h price was not specified yet, 2500 is a placeholder.
DURATION_PRICES: dict[int, int] = {
    1: 1000,
    2: 2000,
    4: 2500,
    6: 3000,
    8: 4000,
    12: 5000,
}

WELCOME_BONUS = 5000
COMPLETION_REWARD = 250  # both parties, after a successful promo

TRIAL_DAYS = 30
SUBSCRIPTION_PRICE_STARS = 250
SUBSCRIPTION_DAYS = 30
SUBSCRIPTION_COINS = 20000

COIN_PACK_UNIT = 1000  # minimum purchase
COIN_PACK_UNIT_STARS = 250

MAX_PROMOS_PER_CHANNEL = 3


def price_for(hours: int) -> int:
    if hours not in DURATION_PRICES:
        raise ValueError(f"Unsupported duration: {hours}h")
    return DURATION_PRICES[hours]


def stars_for_coins(coins: int) -> int:
    if coins < COIN_PACK_UNIT or coins % COIN_PACK_UNIT:
        raise ValueError(f"Coins must be a multiple of {COIN_PACK_UNIT}")
    return coins // COIN_PACK_UNIT * COIN_PACK_UNIT_STARS
