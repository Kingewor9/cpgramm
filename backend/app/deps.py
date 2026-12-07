from fastapi import Depends, Header, HTTPException, status

from .config import get_settings
from .db import get_db
from .security import validate_init_data
from .services import users as users_service


async def get_current_user(authorization: str = Header(default="")) -> dict:
    """Frontend sends:  Authorization: tma <Telegram.WebApp.initData>"""
    if not authorization.startswith("tma "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing Telegram auth")
    settings = get_settings()
    try:
        tg_user = validate_init_data(
            authorization[4:], settings.bot_token, settings.initdata_max_age_seconds
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(e))
    return await users_service.get_or_create(get_db(), tg_user)


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user["_id"] != get_settings().admin_telegram_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return user
