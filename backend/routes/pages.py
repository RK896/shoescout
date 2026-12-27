"""Small server-rendered HTML pages for links clicked from emails."""
from fastapi.responses import HTMLResponse

from mailer import SITE_URL, esc

_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · runningshoedeals.fyi</title>
<style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#f3efe7;color:#1f1c18;
font:16px/1.55 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;padding:24px;box-sizing:border-box}}
main{{max-width:440px;background:#fffdf9;border:1px solid #e4ddd0;border-radius:18px;padding:32px;
box-shadow:0 2px 0 #e4ddd0,0 18px 40px -24px rgba(60,40,20,.35)}}
.brand{{font:600 18px Georgia,serif;margin:0 0 18px}}.brand span{{color:#d9572b}}
h1{{font:600 28px Georgia,serif;margin:0 0 8px}}p{{color:#6b645a;margin:0 0 22px}}
a.btn{{display:inline-block;background:#d9572b;color:#fff;padding:11px 20px;border-radius:10px;
font-weight:600;text-decoration:none;border-bottom:3px solid #a8401c}}
</style></head>
<body><main><p class="brand">runningshoedeals<span>.fyi</span></p>
<h1>{title}</h1><p>{message}</p><a class="btn" href="{site_url}">Back to deals</a></main></body></html>"""


def page(status_code: int, title: str, message: str) -> HTMLResponse:
    body = _PAGE.format(title=esc(title), message=esc(message), site_url=esc(SITE_URL))
    return HTMLResponse(content=body, status_code=status_code)
