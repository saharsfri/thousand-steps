import hashlib
import hmac
import os
import secrets
import time
from datetime import timedelta

import jwt

from .config import settings
from .utils import utcnow

# ---------- رمز عبور ----------
_ITER = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split("$")
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), _ITER)
    return hmac.compare_digest(dk.hex(), dk_hex)


# ---------- JWT ----------
def create_access_token(user_id: int) -> str:
    exp = utcnow() + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "exp": exp}, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


# ---------- توکن QR ----------
def new_checkpoint_secret() -> str:
    return secrets.token_hex(16)


def _sign(checkpoint_id: int, secret: str, window: int) -> str:
    msg = f"{checkpoint_id}:{window}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()[:20]


def _window() -> int:
    return int(time.time() // settings.rotate_seconds)


def make_qr_token(checkpoint_id: int, secret: str, rotating: bool) -> str:
    return _sign(checkpoint_id, secret, _window() if rotating else 0)


def verify_qr_token(checkpoint_id: int, secret: str, rotating: bool, token: str) -> bool:
    # برای QR چرخشی، پنجره‌ی قبلی هم پذیرفته می‌شود (تحمل تأخیر اسکن)
    windows = [_window(), _window() - 1] if rotating else [0]
    given = token.encode("utf-8")  # compare_digest با رشته‌ی غیر ASCII خطا می‌دهد؛ با bytes امن است
    return any(hmac.compare_digest(_sign(checkpoint_id, secret, w).encode(), given) for w in windows)
