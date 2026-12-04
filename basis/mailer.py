"""Outgoing email (password resets, security notices).

Configure any SMTP server in .env. Gmail works with an App Password (myaccount.google.com/apppasswords):

    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=you@gmail.com
    SMTP_PASSWORD=<16-letter app password>
    SMTP_FROM=Basis <you@gmail.com>

Without SMTP settings nothing is sent: the message is written to data/outbox/ and the link is printed in the
server log, so password resets still work on a single computer.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
import threading
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from .config import get_settings

log = logging.getLogger("basis.mail")


def configured() -> bool:
    return bool(os.environ.get("SMTP_HOST"))


def _sender() -> str:
    return os.environ.get("SMTP_FROM") or formataddr(("Basis", os.environ.get("SMTP_USER") or "basis@localhost"))


def _build(to: str, subject: str, text: str, html: str | None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = _sender(), to, subject
    msg["Message-ID"] = make_msgid(domain="basis.local")
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def _deliver(msg: EmailMessage) -> bool:
    if not configured():
        out = get_settings().data_dir / "outbox"
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{abs(hash(msg['Message-ID'])) % 10**6}.eml"
        path.write_bytes(bytes(msg))
        log.warning("SMTP is not set up, so this email was not sent. Saved to %s\n%s", path,
                    msg.get_body(("plain",)).get_content())
        return False
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT") or 587)
    user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    ctx = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as s:
                if user:
                    s.login(user, password or "")
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.starttls(context=ctx)
                if user:
                    s.login(user, password or "")
                s.send_message(msg)
        log.info("sent '%s' to %s", msg["Subject"], msg["To"])
        return True
    except Exception:  # noqa: BLE001 - mail must never take the API down
        log.exception("could not send email to %s via %s:%s", msg["To"], host, port)
        return False


def send(to: str, subject: str, text: str, html: str | None = None, background: bool = True) -> None:
    """Send in a background thread by default, so the API answers in the same time whether or not mail goes out."""
    msg = _build(to, subject, text, html)
    if background:
        threading.Thread(target=_deliver, args=(msg,), daemon=True).start()
    else:
        _deliver(msg)


def layout(heading: str, body_html: str, button: tuple[str, str] | None = None, footer: str = "") -> str:
    btn = ""
    if button:
        label, href = button
        btn = (f'<p style="margin:28px 0"><a href="{href}" style="background:#0f5c4d;color:#ffffff;padding:12px 20px;'
               f'border-radius:6px;text-decoration:none;font-weight:600;display:inline-block">{label}</a></p>')
    return f"""<!doctype html><html><body style="margin:0;background:#f5f6f4;font-family:-apple-system,Segoe UI,Roboto,sans-serif;color:#1d2321">
<div style="max-width:520px;margin:0 auto;padding:32px 24px">
<p style="font-weight:700;font-size:18px;margin:0 0 24px">Basis</p>
<div style="background:#ffffff;border:1px solid #e3e6e2;border-radius:10px;padding:28px">
<h1 style="font-size:18px;margin:0 0 12px">{heading}</h1>
<div style="font-size:14px;line-height:1.6">{body_html}</div>{btn}
<p style="font-size:12px;color:#6b736f;margin:0">{footer}</p>
</div></div></body></html>"""
