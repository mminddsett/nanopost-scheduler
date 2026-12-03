"""Login for the iOS app. Accounts are created with the CLI; there is no sign-up."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from scheduler.db import get_db
from scheduler.deps import CurrentDevice, get_current_device
from scheduler.models import Device, User
from scheduler.security import create_device_token, login_limiter, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)
    device_name: str = Field(default="iPhone", max_length=120)


class UserOut(BaseModel):
    id: str
    name: str
    email: str
    color_hex: str


class LoginResponse(BaseModel):
    token: str
    user: UserOut


def _user_out(user: User) -> UserOut:
    return UserOut(id=str(user.id), name=user.name, email=user.email, color_hex=user.color_hex)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    email = body.email.strip().lower()
    if not login_limiter.allow(f"{_client_ip(request)}:{email}"):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again in a few minutes.")

    user = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
    # verify_password always runs (dummy hash when the user doesn't exist) so timing doesn't reveal emails.
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if user is None or not password_ok or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")

    device = Device(user_id=user.id, name=body.device_name.strip() or "iPhone", last_seen_at=datetime.now(timezone.utc))
    db.add(device)
    await db.commit()
    return LoginResponse(token=create_device_token(user.id, device.id), user=_user_out(user))


@router.get("/me", response_model=UserOut)
async def me(current: CurrentDevice = Depends(get_current_device)) -> UserOut:
    return _user_out(current.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(current: CurrentDevice = Depends(get_current_device), db: AsyncSession = Depends(get_db)) -> None:
    """Revokes this phone's token."""
    device = await db.get(Device, current.device.id)
    if device is not None and device.revoked_at is None:
        device.revoked_at = datetime.now(timezone.utc)
        await db.commit()
