"""Shared FastAPI dependencies."""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from scheduler.db import get_db
from scheduler.models import Device, User
from scheduler.security import decode_device_token

_bearer = HTTPBearer(auto_error=False)
_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)
# Don't write last_seen_at on every request.
_LAST_SEEN_RESOLUTION = timedelta(minutes=5)


class CurrentDevice:
    def __init__(self, user: User, device: Device):
        self.user = user
        self.device = device


async def get_current_device(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> CurrentDevice:
    if credentials is None:
        raise _UNAUTHORIZED
    ids = decode_device_token(credentials.credentials)
    if ids is None:
        raise _UNAUTHORIZED
    user_id, device_id = ids

    device = await db.get(Device, device_id)
    if device is None or device.revoked_at is not None or device.user_id != user_id:
        raise _UNAUTHORIZED
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise _UNAUTHORIZED

    now = datetime.now(timezone.utc)
    if device.last_seen_at is None or now - device.last_seen_at > _LAST_SEEN_RESOLUTION:
        device.last_seen_at = now
        await db.commit()
    return CurrentDevice(user, device)
