"""
Rate limiting keyed on the real client IP behind Render's proxy.

Render appends the connecting client's address to X-Forwarded-For. Anything to
the left of that can be forged by the caller, so we count TRUSTED_PROXY_HOPS
entries in from the right instead of trusting the leftmost one.
"""
import os

from slowapi import Limiter
from starlette.requests import Request

TRUSTED_PROXY_HOPS = int(os.getenv("TRUSTED_PROXY_HOPS", "1"))


def client_ip(request: Request) -> str:
    forwarded = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if forwarded and TRUSTED_PROXY_HOPS > 0:
        return forwarded[-min(TRUSTED_PROXY_HOPS, len(forwarded))]
    return request.client.host if request.client else "unknown"


limiter = Limiter(key_func=client_ip)
