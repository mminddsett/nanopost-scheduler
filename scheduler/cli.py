"""Team account management. There is no sign-up; accounts are created here.

    python -m scheduler.cli migrate
    python -m scheduler.cli create-user --name Emin --email emin@example.com --color 1F6FEB
    python -m scheduler.cli set-password --email emin@example.com
    python -m scheduler.cli deactivate-user --email emin@example.com
    python -m scheduler.cli list-users
    python -m scheduler.cli list-devices
    python -m scheduler.cli revoke-device --id <device-uuid>

Passwords are asked for interactively (never passed on the command line, so they don't end up
in shell history) unless --password-stdin is given.
"""
import argparse
import asyncio
import getpass
import re
import sys
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select

from scheduler.db import SessionLocal
from scheduler.migrate import run_migrations
from scheduler.models import Device, User
from scheduler.security import hash_password

MIN_PASSWORD_LENGTH = 10
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_COLOR_RE = re.compile(r"^[0-9A-Fa-f]{6}$")


class CLIError(Exception):
    pass


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            raise CLIError("Passwords don't match")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise CLIError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    return password


async def _find_user(db, email: str) -> User:
    user = (await db.execute(select(User).where(func.lower(User.email) == email.strip().lower()))).scalar_one_or_none()
    if user is None:
        raise CLIError(f"No user with email {email}")
    return user


async def create_user(name: str, email: str, color: str, password: str) -> User:
    email = email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise CLIError("Invalid email")
    if not _COLOR_RE.match(color):
        raise CLIError("Color must be 6 hex digits, e.g. 1F6FEB")
    async with SessionLocal() as db:
        exists = (await db.execute(select(User.id).where(func.lower(User.email) == email))).first()
        if exists:
            raise CLIError(f"A user with email {email} already exists")
        user = User(name=name.strip(), email=email, color_hex=color.upper(), password_hash=hash_password(password))
        db.add(user)
        await db.commit()
        return user


async def set_password(email: str, password: str) -> None:
    async with SessionLocal() as db:
        user = await _find_user(db, email)
        user.password_hash = hash_password(password)
        await db.commit()


async def set_active(email: str, active: bool) -> None:
    async with SessionLocal() as db:
        user = await _find_user(db, email)
        user.is_active = active
        await db.commit()


async def list_users() -> list[User]:
    async with SessionLocal() as db:
        return list((await db.execute(select(User).order_by(User.name))).scalars())


async def list_devices() -> list[tuple[Device, str]]:
    async with SessionLocal() as db:
        rows = await db.execute(select(Device, User.name).join(User).order_by(Device.created_at))
        return [(d, n) for d, n in rows.all()]


async def revoke_device(device_id: str) -> None:
    async with SessionLocal() as db:
        device = await db.get(Device, uuid.UUID(device_id))
        if device is None:
            raise CLIError("No such device")
        device.revoked_at = device.revoked_at or datetime.now(timezone.utc)
        await db.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scheduler.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("migrate")

    p = sub.add_parser("create-user")
    p.add_argument("--name", required=True)
    p.add_argument("--email", required=True)
    p.add_argument("--color", default="1F6FEB", help="calendar colour, 6 hex digits")
    p.add_argument("--password-stdin", action="store_true")

    p = sub.add_parser("set-password")
    p.add_argument("--email", required=True)
    p.add_argument("--password-stdin", action="store_true")

    for name in ("deactivate-user", "activate-user"):
        sub.add_parser(name).add_argument("--email", required=True)

    sub.add_parser("list-users")
    sub.add_parser("list-devices")
    sub.add_parser("revoke-device").add_argument("--id", required=True)

    args = parser.parse_args(argv)

    try:
        if args.command == "migrate":
            print(asyncio.run(run_migrations()) or "up to date")
        elif args.command == "create-user":
            user = asyncio.run(create_user(args.name, args.email, args.color, _read_password(args.password_stdin)))
            print(f"created {user.name} <{user.email}> id={user.id}")
        elif args.command == "set-password":
            asyncio.run(set_password(args.email, _read_password(args.password_stdin)))
            print("password updated (existing phones stay signed in; revoke them if needed)")
        elif args.command in ("deactivate-user", "activate-user"):
            asyncio.run(set_active(args.email, args.command == "activate-user"))
            print("done")
        elif args.command == "list-users":
            for u in asyncio.run(list_users()):
                print(f"{u.id}  {u.name:<12} {u.email:<32} #{u.color_hex}  {'active' if u.is_active else 'INACTIVE'}")
        elif args.command == "list-devices":
            for d, name in asyncio.run(list_devices()):
                state = f"revoked {d.revoked_at:%Y-%m-%d}" if d.revoked_at else "active"
                seen = f"{d.last_seen_at:%Y-%m-%d %H:%M}" if d.last_seen_at else "never"
                print(f"{d.id}  {name:<12} {d.name:<20} last seen {seen}  {state}")
        elif args.command == "revoke-device":
            asyncio.run(revoke_device(args.id))
            print("revoked")
    except CLIError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
