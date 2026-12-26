"""Password recovery delivery. Local file delivery is deliberately opt-in."""
import logging
import os
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit
from . import store

log = logging.getLogger(__name__)
LOOPBACK = {"localhost", "127.0.0.1", "::1"}

def config():
    mode = os.getenv("RESET_EMAIL_MODE", "disabled").strip().lower()
    public_url = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "http://127.0.0.1:8000").rstrip("/")
    url = urlsplit(public_url)
    if (url.scheme not in {"http", "https"} or not url.hostname or
        url.username or url.password or url.path or url.query or url.fragment or
        (url.scheme != "https" and url.hostname not in LOOPBACK)):
        raise store.Problem("Password reset email is not configured. Contact support.", "RESET_UNAVAILABLE", 503)
    if mode == "local":
        if url.hostname not in LOOPBACK:
            raise store.Problem("Local reset mode is only available for development.","RESET_UNAVAILABLE",503)
        return {"mode": mode, "public_url": public_url, "sender": "twiggy@localhost"}
    if mode != "smtp":
        raise store.Problem("Password reset email is not configured. Contact support.","RESET_UNAVAILABLE",503)
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip()
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    security = os.getenv("SMTP_SECURITY", "starttls").strip().lower()
    try:
        port = int(os.getenv("SMTP_PORT", "465" if security == "ssl" else "587"))
    except ValueError:
        port = 0
    if not host or not sender or not 1 <= port <= 65535 or security not in {"ssl","starttls"} or bool(username) != bool(password):
        raise store.Problem("Password reset email is not configured. Contact support.","RESET_UNAVAILABLE",503)
    return {"mode":mode,"public_url":public_url,"host":host,"sender":sender,"username":username,"password":password,"security":security,"port":port}

def deliver(email, token, cfg):
    # Fragment is not sent to the web server or included in request logs.
    link = f"{cfg['public_url']}/#reset={token}"
    message = EmailMessage()
    message["Subject"] = "Reset your Twiggy Genie password"
    message["From"] = cfg["sender"]
    message["To"] = email
    message.set_content(f"Reset your Twiggy Genie password using this link:\n\n{link}\n\nThis link expires in 15 minutes and works only once. If you did not request it, ignore this email.")
    if cfg["mode"] == "local":
        outbox = Path(store.db_path()).resolve().parent / "reset_emails"
        outbox.mkdir(parents=True, exist_ok=True, mode=0o700)
        dest = outbox / f"reset-{secrets.token_hex(10)}.txt"
        # Not in the web directory; never return the link through the API.
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write((f"To: {email}\nSubject: {message['Subject']}\n\n" + message.get_content()).encode("utf-8"))
        return
    context = ssl.create_default_context()
    if cfg["security"] == "ssl":
        client = smtplib.SMTP_SSL(cfg["host"],cfg["port"],timeout=15,context=context)
    else:
        client = smtplib.SMTP(cfg["host"],cfg["port"],timeout=15)
    with client as smtp:
        if cfg["security"] == "starttls":
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
        if cfg["username"]:
            smtp.login(cfg["username"],cfg["password"])
        smtp.send_message(message)

def request_reset(email,cfg):
    try:
        token=store.issue_password_reset(email)
        if token:
            deliver(email.strip().lower(),token,cfg)
    except Exception:
        # Never log the email, password, or raw reset token.
        log.error("Password reset delivery failed; check mail configuration.")
