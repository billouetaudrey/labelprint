"""Simple, stateless HMAC-signed session cookie authentication for LabelPrint."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

from fastapi import Request

SESSION_COOKIE_NAME = "labelprint_session"
SESSION_MAX_AGE = 30 * 24 * 3600  # 30 days

_EPHEMERAL_SECRET: str | None = None


def is_auth_enabled() -> bool:
    """Return True unless AUTH_ENABLED is explicitly disabled."""
    raw = os.environ.get("AUTH_ENABLED", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def get_auth_credentials() -> tuple[str, str]:
    """Return (username, password) from environment variables."""
    username = os.environ.get("AUTH_USERNAME", "admin").strip()
    password = os.environ.get("AUTH_PASSWORD", "")
    return username, password


def get_session_secret() -> str:
    """Return SESSION_SECRET from env, or persist/reuse a generated secret."""
    global _EPHEMERAL_SECRET
    env_secret = os.environ.get("SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret

    config_path = Path(os.environ.get("LABELPRINT_CONFIG_PATH", "/data/config.json"))
    secret_file = config_path.parent / ".session_secret"
    try:
        if secret_file.exists():
            stored = secret_file.read_text(encoding="utf-8").strip()
            if stored:
                return stored
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_urlsafe(32)
        secret_file.write_text(generated, encoding="utf-8")
        return generated
    except OSError:
        if _EPHEMERAL_SECRET is None:
            _EPHEMERAL_SECRET = secrets.token_urlsafe(32)
        return _EPHEMERAL_SECRET


def verify_credentials(username: str, password: str) -> bool:
    """Constant-time verification of username and password."""
    expected_user, expected_pass = get_auth_credentials()
    if not expected_pass:
        return False
    user_ok = secrets.compare_digest(username.encode("utf-8"), expected_user.encode("utf-8"))
    pass_ok = secrets.compare_digest(password.encode("utf-8"), expected_pass.encode("utf-8"))
    return user_ok and pass_ok


def create_session_token(username: str, max_age: int = SESSION_MAX_AGE) -> str:
    """Create an HMAC-SHA256 signed session token."""
    exp = int(time.time()) + max_age
    payload = f"{username}|{exp}".encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload).decode("ascii")
    sig = hmac.new(
        get_session_secret().encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_session_token(token: str | None) -> str | None:
    """Validate a signed session token and return the username if valid."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(
            get_session_secret().encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not secrets.compare_digest(sig, expected_sig):
            return None
        payload = base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8")
        username, exp_str = payload.rsplit("|", 1)
        if int(exp_str) < int(time.time()):
            return None
        return username
    except Exception:
        return None


def get_authenticated_user(request: Request) -> str | None:
    """Return the authenticated username from the session cookie, or None."""
    if not is_auth_enabled():
        return "anonymous"
    token = request.cookies.get(SESSION_COOKIE_NAME)
    return verify_session_token(token)


def is_https_request(request: Request) -> bool:
    """Detect HTTPS directly or behind a reverse proxy via X-Forwarded-Proto."""
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return proto == "https" or request.url.scheme == "https"


def sanitize_next_url(next_url: str | None) -> str:
    """Ensure redirect target stays on-origin."""
    if not next_url or not next_url.startswith("/") or next_url.startswith("//"):
        return "/"
    return next_url
