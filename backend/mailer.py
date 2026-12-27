"""
SMTP sending and the shared email look (light "cardstock" theme, inline styles).

Env: SMTP_HOST (smtp.gmail.com), SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD
(a Gmail App Password), SMTP_FROM_NAME. All scraped/user values must be
escaped by the caller before they reach html bodies; `esc` is provided.
"""
import html as html_lib
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger("shoescout")

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "runningshoedeals.fyi")
SITE_URL = os.getenv("SITE_URL", "https://runningshoedeals.fyi").rstrip("/")
API_URL = os.getenv("API_URL", "https://shoescout.onrender.com").rstrip("/")

PAPER, CARD, INK, MUTED, CLAY, MOSS = "#f3efe7", "#fffdf9", "#1f1c18", "#6b645a", "#d9572b", "#3f7d4e"
FONT = "Georgia,'Times New Roman',serif"
BODY_FONT = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"


def email_features_enabled() -> bool:
    """Price alerts and Deal Hunter are paused unless EMAIL_FEATURES=on."""
    return os.getenv("EMAIL_FEATURES", "off").lower() == "on"


def require_email_features() -> None:
    from fastapi import HTTPException
    if not email_features_enabled():
        raise HTTPException(status_code=503, detail="Email alerts are paused for now.")


def esc(value) -> str:
    return html_lib.escape(str(value or ""), quote=True)


def is_configured() -> bool:
    return bool(SMTP_USER and SMTP_PASSWORD)


def button(href: str, label: str, color: str = CLAY) -> str:
    return (f'<a href="{esc(href)}" style="display:inline-block;background:{color};color:#fff;'
            f'padding:12px 22px;border-radius:10px;font:600 15px {BODY_FONT};text-decoration:none;'
            f'border-bottom:3px solid rgba(0,0,0,.25)">{esc(label)}</a>')


def layout(title: str, inner_html: str, footer_html: str = "") -> str:
    """Wrap inner HTML in the site's email shell. `title`/`inner_html` must already be safe."""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title></head>
<body style="margin:0;background:{PAPER};color:{INK};font:15px/1.55 {BODY_FONT}">
<table width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER};padding:28px 12px"><tr><td align="center">
<table width="560" cellpadding="0" cellspacing="0" style="max-width:560px;background:{CARD};border:1px solid #e4ddd0;border-radius:16px;box-shadow:0 2px 0 #e4ddd0">
<tr><td style="padding:22px 28px 6px;font:600 22px {FONT};color:{INK}">runningshoedeals<span style="color:{CLAY}">.fyi</span></td></tr>
<tr><td style="padding:8px 28px 26px">{inner_html}</td></tr>
<tr><td style="padding:16px 28px 22px;border-top:1px solid #ece6da;color:{MUTED};font-size:12px">{footer_html}</td></tr>
</table></td></tr></table></body></html>"""


def build_message(to: str, subject: str, html: str, plain: str) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{SMTP_FROM_NAME} <{SMTP_USER}>"
    msg["To"] = to
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html, "html"))
    return msg


def send(msg: MIMEMultipart, to: str, extra_headers: dict = None) -> bool:
    """Send one message. Returns False (and logs) instead of raising."""
    if not is_configured():
        logger.warning("SMTP not configured; skipping email")
        return False
    for key, value in (extra_headers or {}).items():
        msg[key] = value
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, [to], msg.as_string())
        return True
    except Exception:
        logger.exception("Email send failed")
        return False
