# 👟 runningshoedeals.fyi

Running-shoe deal tracker (repo name: ShoeScout). It scrapes 19 retailers every 6 hours, keeps price history, and tells you whether a price is actually good: typical price, all-time lows, and a buy-or-wait verdict. On top of that are Reddit review intelligence, natural-language search, a tool-using AI shoe finder, and a "Deal Hunter" that keeps searching for you.

## Features

- **Deal quality, not just "% off"**: typical (90-day median) price, all-time and 90-day lows, drop cadence, and a buy / wait / fair verdict that always shows its reason. 30-day sparklines on every card.
- **Natural-language search**: "wide trail shoes under $100" becomes hard filters (width, terrain, price), and the rest is ranked by Cohere embeddings held in an in-memory matrix.
- **AI shoe finder**: Claude with tools (catalog search, price history, reviews, deals). Remembers the conversation and answers with shoe cards you can buy from.
- **Colorways and color filter**: every colorway is kept with its own image and cheapest listing; filter by color, gender-aware sizes (a women's 8 never matches a men's 8).
- **One entry per shoe**: colorways, naming variants ("Men's ASICS Gel-Cumulus® 28 Black/Blue Running Shoe") and messy brand fields collapse into one shoe (`identity.py`), so prices compare across retailers.
- **Most-loved leaderboard**: community votes (one per shoe per visitor, IPs stored only as salted hashes), all-time and this week.
- **Email features (paused)**: price alerts and the Deal Hunter are built (double opt-in, unsubscribe tokens) but off until `EMAIL_FEATURES=on` (API + scraper) and `VITE_EMAIL_FEATURES=on` (frontend).
- **Reddit review intelligence**: summaries, pros/cons, sentiment, reported mileage ("~400 miles") and fit consensus ("runs small").
- **Shoe pages** at real URLs (`/shoe/<model>`), compare up to 3, a ♡ watchlist in localStorage, the **Shoe Galaxy** embedding map, and a price index.

## Architecture

| Piece | What it does |
|---|---|
| `backend/main.py` | App wiring only (CORS, security headers, rate limiting, error handling). |
| `backend/routes/` | `shoes` (catalog, search, deals, stats, galaxy), `reviews`, `assistant` (chat), `alerts_api`, `hunts_api`, `admin`. All GET paths are read-only. |
| `backend/catalog.py` | Pure deal math and response shaping (`derive_fields`, `prepare_shoe_response`). |
| `backend/ingest.py` + `classify.py` + `identity.py` | Shared scrape ingest; gender/road-trail inference; shoe identity (brand aliases, colorway stripping, merge key). |
| `backend/scrape_runner.py` | GitHub Actions job: scrape → hide non-shoes → merge duplicate shoes (originals backed up to `shoes_merge_backup`) → sweep stale listings → embed → derive deal fields → review stats → price index → galaxy → (alerts → hunts when email is on). `--post-only` skips scraping; `--merge-dry-run` previews the merge. |
| `worker/index.js` | Cloudflare Worker: serves the site and pings the API every 10 minutes (cron) so Render never cold-starts. |
| `backend/enrich_reviews.py` | Weekly review enrichment (after the Reddit scrape). |
| `frontend/src/` | `lib/` (API client, router, catalog query, watchlist), `components/`, `App.jsx`. |

| Layer | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, MongoDB Atlas (pymongo 4), slowapi, Sentry |
| AI | Cohere `embed-english-light-v3.0` (search), Claude via `anthropic` (chat, hunts, review extraction) |
| Frontend | React 19, Vite, Vitest + Testing Library |
| Deploy | Render (API), Cloudflare Worker `shoescout` (frontend, `wrangler.jsonc`), GitHub Actions (scrapes, tests, keep-alive ping) |

## Environment Variables

Production: frontend at **https://runningshoedeals.fyi** (Cloudflare Worker), API at **https://shoescout.onrender.com** (Render).

### Backend (Render env, or `backend/.env` locally)

| Variable | Required | Description |
|----------|----------|-------------|
| `MONGO_URI` | Yes | MongoDB Atlas connection string. |
| `ADMIN_KEY` | Yes | Long random string (`openssl rand -hex 32`); sent as `X-Admin-Key` to admin endpoints. Admin endpoints are locked when unset. |
| `COHERE_API_KEY` | Yes | Embeddings for semantic search, chat retrieval and similar shoes. |
| `ANTHROPIC_API_KEY` | Yes | Chatbot, review summaries, pros/cons. |
| `CORS_ORIGINS` | No | Comma-separated allowed origins. Default: `https://runningshoedeals.fyi,https://www.runningshoedeals.fyi,http://localhost:5173`. |
| `SITE_URL` | No | Public frontend URL used in emails. Default `https://runningshoedeals.fyi`. |
| `API_URL` | No | Public backend URL used for email unsubscribe links. Default `https://shoescout.onrender.com`. |
| `SMTP_USER` / `SMTP_PASSWORD` | For alerts | Gmail address + app password for price-alert emails. |
| `SENTRY_DSN` | No | Error reporting. Sample rates via `SENTRY_TRACES_SAMPLE_RATE` / `SENTRY_PROFILES_SAMPLE_RATE` (default 0.1). |
| `HF_TOKEN` | No | Hugging Face fallback for summaries when Anthropic is unavailable. |
| `CHAT_MODEL` | No | Claude model for chat and hunt notes. Default `claude-haiku-4-5-20251001`. |
| `CHAT_DAILY_LIMIT` | No | Global cap on chat requests per UTC day (cost ceiling). Default 1000. |
| `HUNT_EMAILS_PER_RUN` | No | Max Deal Hunter emails per scrape run. Default 200. |
| `MAX_REVIEW_ENRICHMENTS` | No | Max reviews enriched per weekly run. Default 300. |
| `EMAIL_FEATURES` | No | `on` enables price alerts and Deal Hunter (API endpoints + scraper emails). Default off. |
| `VOTE_SALT` | No | Secret for hashing voter IPs. Falls back to `ADMIN_KEY`. Keep it stable or old votes stop matching. |

**Render build command:** `pip install -r requirements.txt` (Root Directory `backend`).
**Start command:** `gunicorn main:app --workers 1 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT`

### Frontend (build time)

| Variable | Required | Description |
|----------|----------|-------------|
| `VITE_API_URL` | No | Backend API URL. Production builds default to `https://shoescout.onrender.com`. |

### GitHub Actions secrets

`MONGO_URI`, `ANTHROPIC_API_KEY`, `COHERE_API_KEY`, `SMTP_USER`, `SMTP_PASSWORD`. Failure issues use the built-in `GITHUB_TOKEN`.

## Setup (local)

1. **Backend**
   ```bash
   cd backend
   pip install -r requirements-dev.txt
   cp .env.example .env        # fill in MONGO_URI etc.
   uvicorn main:app --reload
   pytest                      # 150 tests, in-memory Mongo (mongomock)
   ```
2. **Frontend**
   ```bash
   cd frontend
   npm install
   npm run dev                 # API defaults to http://localhost:8000
   npm test                    # Vitest
   ```
3. **Catalog jobs**
   - Full scrape + all post-processing: `python backend/scrape_runner.py`
   - Post-processing only (deal fields, stats, alerts, hunts): `python backend/scrape_runner.py --post-only`, or run the **Scraping Automator** workflow with "post_only" ticked.
   - Reddit reviews: the weekly **Reddit review scraper** workflow (scrape + `enrich_reviews.py`).
