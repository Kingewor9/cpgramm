import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import scheduler
from . import telegram as tg
from .config import get_settings
from .db import close_db, init_db
from .errors import ServiceError
from .routers import admin, auth, billing, bot, campaigns, channels, media, partners, requests, send

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("cpgram")


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    await init_db()
    if s.public_api_url:
        try:
            await tg.set_webhook(f"{s.public_api_url.rstrip('/')}/bot/webhook", s.webhook_secret)
            log.info("webhook registered")
        except tg.TelegramError as e:
            log.error("could not register webhook: %s", e)
    stop = asyncio.Event()
    task = asyncio.create_task(scheduler.run(stop)) if s.scheduler_enabled else None
    yield
    stop.set()
    if task:
        await task
    await tg.aclose()
    await close_db()


app = FastAPI(title="CP Gram 2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().webapp_url.rstrip("/")],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ServiceError)
async def service_error(_: Request, e: ServiceError):
    return JSONResponse({"detail": e.message}, status_code=e.status)


for r in (auth, channels, send, requests, campaigns, partners, billing, media, admin, bot):
    app.include_router(r.router)


@app.get("/health")
async def health():
    return {"ok": True}
