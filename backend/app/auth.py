"""The password (ADMIN_PASSWORD) in front of everything: these are cameras, so there is no open mode.

Unlocking sets an HttpOnly cookie holding a signed expiry; the signing key is
derived from the password plus a per-install secret, so changing the password logs everyone out.
"""
import hashlib
import hmac
import secrets
import time

from fastapi import Request

from . import config
from .db import Database

COOKIE = "reolink_dashboard_admin"
MAX_AGE = 30 * 86400


class Auth:
    def __init__(self, db: Database):
        self.password = config.ADMIN_PASSWORD
        secret = db.get_setting("auth_secret")
        if not secret:
            secret = secrets.token_hex(32)
            db.set_setting("auth_secret", secret)
        self._key = hashlib.sha256(f"{secret}:{self.password}".encode()).digest()

    @property
    def ready(self) -> bool:
        """Whether a password has been set. Until then nobody gets in."""
        return bool(self.password)

    def check_password(self, password: str) -> bool:
        return self.ready and hmac.compare_digest(password.encode(), self.password.encode())

    def make_token(self) -> str:
        exp = str(int(time.time()) + MAX_AGE)
        sig = hmac.new(self._key, exp.encode(), hashlib.sha256).hexdigest()
        return f"{exp}.{sig}"

    def valid(self, token: str | None) -> bool:
        if not token or "." not in token:
            return False
        exp, sig = token.split(".", 1)
        expected = hmac.new(self._key, exp.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected) and exp.isdigit() and int(exp) > time.time()

    def authenticated(self, request: Request) -> bool:
        return self.ready and self.valid(request.cookies.get(COOKIE))

    def is_manager(self, request: Request) -> bool:
        """Whether it's dash-manager asking, with the token it started the app with."""
        given = request.headers.get("authorization", "")
        return bool(config.SUMMARY_TOKEN) and hmac.compare_digest(
            given.encode(), f"Bearer {config.SUMMARY_TOKEN}".encode())
