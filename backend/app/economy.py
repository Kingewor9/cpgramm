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

PLAN_DURATION_DAYS = 30
PAID_PLANS = ("starter", "pro", "agency")

PLANS: dict[str, dict] = {
    "free": {
        "id": "free",
        "name": "Free Tier",
        "tier": 0,
        "stars": 0,
        "days": None,
        "max_channels": 1,
        "max_promos": 1,
        "coins_bonus": WELCOME_BONUS,
        "one_time_bonus": True,
    },
    "starter": {
        "id": "starter",
        "name": "Starter",
        "tier": 1,
        "stars": 350,
        "days": PLAN_DURATION_DAYS,
        "max_channels": 2,
        "max_promos": 3,
        "coins_bonus": 10_000,
        "one_time_bonus": False,
    },
    "pro": {
        "id": "pro",
        "name": "Pro",
        "tier": 2,
        "stars": 750,
        "days": PLAN_DURATION_DAYS,
        "max_channels": 5,
        "max_promos": 5,
        "coins_bonus": 50_000,
        "one_time_bonus": False,
    },
    "agency": {
        "id": "agency",
        "name": "Agency",
        "tier": 3,
        "stars": 1_500,
        "days": PLAN_DURATION_DAYS,
        "max_channels": 10,
        "max_promos": 5,
        "coins_bonus": 100_000,
        "one_time_bonus": False,
    },
}

MAX_PROMOS_CAP = max(p["max_promos"] for p in PLANS.values())

COIN_PACK_UNIT = 1000  # minimum purchase
COIN_PACK_UNIT_STARS = 250


def get_plan(plan_id: str) -> dict:
    if plan_id not in PLANS:
        raise ValueError(f"Unsupported plan: {plan_id}")
    return PLANS[plan_id]


def price_for(hours: int) -> int:
    if hours not in DURATION_PRICES:
        raise ValueError(f"Unsupported duration: {hours}h")
    return DURATION_PRICES[hours]


def stars_for_coins(coins: int) -> int:
    if coins < COIN_PACK_UNIT or coins % COIN_PACK_UNIT:
        raise ValueError(f"Coins must be a multiple of {COIN_PACK_UNIT}")
    return coins // COIN_PACK_UNIT * COIN_PACK_UNIT_STARS
