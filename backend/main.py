"""
runningshoedeals.fyi API: app wiring only. Endpoints live in routes/.

Read paths are pure (no Cohere/Claude calls or writes on GET). Heavy work
(scraping, embeddings, deal math, review enrichment, hunts) runs in the
GitHub Actions jobs: scrape_runner.py and enrich_reviews.py.
"""
import json
import logging
import os

import sentry_sdk
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

load_dotenv()

import db  # noqa: E402  (after load_dotenv so MONGO_URI is visible)
import embeddings  # noqa: E402
from rate_limit import limiter  # noqa: E402
from routes import admin, alerts_api, assistant, hunts_api, reviews, shoes  # noqa: E402

SENTRY_DSN = os.getenv("SENTRY_DSN")
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[StarletteIntegration(transaction_style="endpoint"), FastApiIntegration()],
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")),
        profiles_sample_rate=float(os.getenv("SENTRY_PROFILES_SAMPLE_RATE", "0.1")),
    )


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {"timestamp": self.formatTime(record), "level": record.levelname,
                 "message": record.getMessage(), "module": record.module}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


logger = logging.getLogger("shoescout")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(JsonFormatter())
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)

DEFAULT_CORS_ORIGINS = "https://runningshoedeals.fyi,https://www.runningshoedeals.fyi,http://localhost:5173"
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",") if o.strip()]
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}

app = FastAPI(title="runningshoedeals.fyi API")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """Log the detail server-side; never leak exception text to clients."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/")
def read_root():
    return {"message": "runningshoedeals.fyi API is live!"}


@app.get("/health")
def health_check():
    try:
        db.get_collection().find_one({}, {"_id": 1})
        return {"status": "healthy", "database": "connected", "embeddings": embeddings.EMBEDDINGS_AVAILABLE}
    except Exception:
        logger.exception("Health check failed")
        return JSONResponse(status_code=503, content={"status": "unhealthy", "database": "disconnected"})


for module in (shoes, reviews, assistant, alerts_api, hunts_api, admin):
    app.include_router(module.router)


@app.get("/debug/client-ip", include_in_schema=False)
def debug_client_ip(request: Request):
    """TEMPORARY: echo the caller's own forwarding headers to calibrate TRUSTED_PROXY_HOPS."""
    from rate_limit import client_ip
    return {
        "x_forwarded_for": request.headers.get("x-forwarded-for"),
        "true_client_ip": request.headers.get("true-client-ip"),
        "cf_connecting_ip": request.headers.get("cf-connecting-ip"),
        "peer": request.client.host if request.client else None,
        "rate_limit_key": client_ip(request),
    }
