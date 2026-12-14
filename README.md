# 👟 ShoeScout

**ShoeScout** is a full-stack running shoe deal aggregator that helps users find the best prices and community reviews. It combines retailer scraping, Reddit review insights, and semantic search so users can compare shoes and discover options by intent (e.g. "comfortable daily trainer").

## 📽️ Demo

![Project Demo](assets/demo.gif)

## Features

- **Search & Compare** — Find shoes by brand or model and compare prices across retailers (New Balance, Running Warehouse, Nike).
- **Semantic Search** — Search by intent using SBERT (Sentence Transformers). Embeddings include Reddit review text for better relevance (e.g. "lightweight", "daily trainer").
- **Reddit Review Insights** — Ingest posts and comments from r/RunningShoeGeeks; fuzzy-match to shoes; show summaries, pros/cons, and links to Reddit.
- **Up-to-date Data** — Retailer scraping and Reddit ingestion run on a schedule (e.g. GitHub Actions) so prices and reviews stay current.

## 🛠 Tech Stack

| Layer        | Tech |
|-------------|------|
| **Backend** | Python, FastAPI, MongoDB |
| **Frontend**| React, Vite |
| **Scraping**| Selenium (retailers), Requests (Reddit JSON API) |
| **ML / NLP**| Sentence Transformers (SBERT), Hugging Face Inference (summarization), keyword-based pros/cons |
| **Deploy**  | Render (backend), GitHub Pages (frontend), GitHub Actions (scraping, deploy, ping) |

## Environment Variables

Production: frontend at **https://runningshoedeals.fyi** (GitHub Pages), API at **https://shoescout.onrender.com** (Render).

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

**Render build command:** `pip install -r requirements.txt` (Root Directory `backend`).
**Start command:** `gunicorn main:app --workers 1 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT`

### Frontend (build time)

| Variable | Required | Description |
|----------|----------|-------------|
| `VITE_API_URL` | Yes (prod) | Backend API URL, e.g. `https://shoescout.onrender.com`. |

### GitHub Actions secrets

`MONGO_URI`, `ANTHROPIC_API_KEY`, `COHERE_API_KEY`, `SMTP_USER`, `SMTP_PASSWORD`, `VITE_API_URL`. The deploy workflow uses the built-in `GITHUB_TOKEN`; no PAT needed.

## Setup (local)

1. **Backend**
   ```bash
   cd backend
   pip install -r requirements-dev.txt   # includes pytest
   cp .env.example .env   # add MONGO_URI (and optional HF token)
   uvicorn main:app --reload
   ```
2. **Frontend**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Default API URL is `http://localhost:8000`. Override with `VITE_API_URL` if needed.

3. **Scraping (optional)**  
   Retailer scrape: `python backend/scrape_runner.py`  
   Reddit reviews: `POST /scrape_reviews` on the running API, or call `scrape_and_store_reviews()` from `scraper.reddit_scraper`.

4. **Pre-computing embeddings (for Render 512MB)**  
   When `DISABLE_EMBEDDINGS=1`, the backend does not load Sentence Transformers and does not generate shoe embeddings. To have semantic search work on Render, run the app **locally once** (with `DISABLE_EMBEDDINGS` unset) and open `GET /shoes` so embeddings are generated and stored in MongoDB. Or run a script that connects to the same MongoDB, loads the model, and writes embeddings for all shoes. After that, Render can serve search by encoding only the user query via the Hugging Face API.

## To Do

- Add more retailer scrapers (e.g. Adidas, Zappos).
- Add sorting and filtering (e.g. by price, brand).
- Optional: Docker for one-command local run.
