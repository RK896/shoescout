"""
Rate limiting keyed on the real client IP behind Render.

Measured on Render (2026-12-26): requests pass Cloudflare, then Render's load
balancer, so X-Forwarded-For looks like "<anything the client sent>, <client>,
<cloudflare>, <10.x internal>". The rightmost entry is the internal hop (every
visitor would share one bucket) and the leftmost is client-controlled.
Cloudflare always overwrites CF-Connecting-IP with the real client (True-Client-IP
is the fallback), so those are trusted first.
"""
from slowapi import Limiter
from starlette.requests import Request

_TRUSTED_HEADERS = ("cf-connecting-ip", "true-client-ip")


def client_ip(request: Request) -> str:
    for header in _TRUSTED_HEADERS:
        value = request.headers.get(header, "").strip()
        if value:
            return value
    return request.client.host if request.client else "unknown"


limiter = Limiter(key_func=client_ip)
