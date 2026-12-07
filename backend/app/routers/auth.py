from fastapi import APIRouter, Depends

from ..config import get_settings
from ..deps import get_current_user
from ..services.users import subscription_state

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/session")
async def session(user: dict = Depends(get_current_user)):
    return {
        "id": user["_id"],
        "first_name": user.get("first_name", ""),
        "username": user.get("username"),
        "coins": user["coins"],
        "is_admin": user["_id"] == get_settings().admin_telegram_id,
        "subscription": subscription_state(user),
    }
