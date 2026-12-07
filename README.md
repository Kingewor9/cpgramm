# CP Gram 2.0

Telegram mini app for cross promotions between channel admins. The mini app is the interface; the bot (@cpgramm_bot) posts, schedules, deletes and notifies on autopilot.

```
cpgram/
  backend/    FastAPI + MongoDB (Motor). Deploy to Render.
  frontend/   React + TypeScript + Vite. Deploy to Vercel.
```

## 1. Run locally

**Backend**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # fill in BOT_TOKEN, MONGO_URI, ADMIN_TELEGRAM_ID, WEBAPP_URL
python -m pytest -q         # 16 tests: coin ledger, request lifecycle, validators, stats parser
uvicorn app.main:app --reload
```

**Frontend**
```bash
cd frontend
npm install
cp .env.example .env        # VITE_API_URL=http://localhost:8000 (or your Render URL)
npm run dev
```
The app only works inside Telegram (it reads the signed `initData`). For local testing, expose the dev server with an https tunnel (ngrok / cloudflared) and point the bot's Web App URL at it.

## 2. Deploy

1. **BotFather**: create @cpgramm_bot, then `/newapp` (or Menu Button) and set the Web App URL to your Vercel URL. Stars payments need no extra setup.
2. **Render** (backend): new Web Service from `backend/`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set the env vars from `.env.example`. `PUBLIC_API_URL` is your Render URL; the webhook registers itself on startup. Run exactly **one instance**, because the scheduler lives inside it.
3. **Vercel** (frontend): import `frontend/`, framework Vite, env `VITE_API_URL` = your Render URL.
4. Put your Vercel URL in `WEBAPP_URL` on Render (used for CORS and "Open app" buttons), redeploy.
5. Open the bot, tap Open CP Gram. You see the Admin tab because your Telegram ID is `ADMIN_TELEGRAM_ID`.

## 3. How it works

| Piece | Behaviour |
|---|---|
| Coins | Every movement goes through an idempotent ledger. Balances can never go negative. |
| Send request | Sender pays up front (1h 1,000 / 2h 2,000 / 4h 2,500 / 6h 3,000 / 8h 4,000 / 12h 5,000). |
| Accept | Accepter picks a promo to run on the sender's channel and is credited the sender's cost. |
| Decline / expire | Sender is refunded. Pending requests expire 5 minutes before the start time. |
| Campaign start | At the scheduled time the bot posts both promos (image, text, CTA button). |
| Campaign end | Bot deletes both posts, both admins earn 250 coins, the pair appears in Partners. |
| Failure | If posting fails, posts are cleaned up, sender is refunded, accepter credit is reversed. |
| Subscription | 30-day free trial, then 250 Stars/month (+20,000 coins). Expired users cannot send. |
| Slots | Counts promos a channel receives (pending + accepted) and hosts (accepted) per UTC day, plus overlap checks. |

Pricing and rules live in `backend/app/economy.py`. **The 4h price (2,500) is a placeholder.**

## 4. Things to know

- **Average 24h views**: the Bot API does not expose post views. For public channels the backend reads the public preview page (`t.me/s/<username>`) and averages posts from the last 24h (falls back to the last 5 posts if nothing was posted). **Private channels show "unavailable"**; to support them, add an MTProto (Telethon) provider in `backend/app/channel_stats.py`.
- **Times are UTC.** Admins set their accepted times in UTC; the Send screen shows them in the viewer's local time.
- Channel ownership is verified when the user taps Verify bot: the bot must be an admin with Post + Delete rights and the user must be an admin of that channel.
- If the bot loses admin rights, the channel is hidden from discovery until it is restored.
- Broadcast text supports Telegram HTML (`<b>`, `<i>`, `<a href>`).
- Not tested against live Telegram or MongoDB in this build: the business logic is tested on an in-memory Mongo with Telegram calls mocked. Do a smoke test with a real channel before launch.
