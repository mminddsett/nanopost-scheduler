"""Passwords (bcrypt) and device tokens (JWT, HS256, own secret)."""
import time
import uuid
from collections import defaultdict, deque

import bcrypt
import jwt

from scheduler.config import get_settings

_ISSUER = "nanopost-scheduler"
# Precomputed hash used when the email doesn't exist, so a login takes the same time either way.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), (password_hash or _DUMMY_HASH).encode())
    except ValueError:
        return False


def create_device_token(user_id: uuid.UUID, device_id: uuid.UUID) -> str:
    settings = get_settings()
    now = int(time.time())
    payload = {
        "iss": _ISSUER,
        "sub": str(user_id),
        "tid": str(device_id),
        "iat": now,
        "exp": now + settings.TOKEN_EXPIRE_DAYS * 86_400,
    }
    return jwt.encode(payload, settings.SCHEDULER_JWT_SECRET, algorithm="HS256")


def decode_device_token(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    """Returns (user_id, device_id) for a valid token, otherwise None."""
    try:
        payload = jwt.decode(
            token,
            get_settings().SCHEDULER_JWT_SECRET,
            algorithms=["HS256"],
            issuer=_ISSUER,
            options={"require": ["exp", "sub", "tid", "iss"]},
        )
        return uuid.UUID(payload["sub"]), uuid.UUID(payload["tid"])
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


class LoginRateLimiter:
    """In-memory sliding window per key. Fine for one API process (we run --workers 1)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        settings = get_settings()
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > settings.LOGIN_WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= settings.LOGIN_MAX_ATTEMPTS:
            return False
        hits.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


login_limiter = LoginRateLimiter()
