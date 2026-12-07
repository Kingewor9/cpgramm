from fastapi import APIRouter, HTTPException, Response

from .. import telegram as tg
from ..db import get_db
from ..utils import parse_oid

router = APIRouter(prefix="/api/media", tags=["media"])
_cache: dict[str, tuple[bytes, str]] = {}


@router.get("/channels/{cid}/photo")
async def channel_photo(cid: str):
    """Channel profile photos, proxied so the bot token never reaches the browser."""
    oid = parse_oid(cid)
    c = oid and await get_db().channels.find_one({"_id": oid}, {"photo_file_id": 1})
    if not c or not c.get("photo_file_id"):
        raise HTTPException(404)
    fid = c["photo_file_id"]
    if fid not in _cache:
        try:
            _cache[fid] = await tg.fetch_file(fid)
        except Exception:  # noqa: BLE001
            raise HTTPException(404)
        if len(_cache) > 500:
            _cache.pop(next(iter(_cache)))
    data, ctype = _cache[fid]
    return Response(content=data, media_type=ctype, headers={"Cache-Control": "public, max-age=3600"})
