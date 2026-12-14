import asyncio
import base64
import binascii
import io
import time
from collections import defaultdict
from datetime import timedelta

import pyotp
import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import COOKIE_NAME, current_user
from app.config import settings
from app.crypto import decrypt, encrypt
from app.db import get_session
from app.models import User, UserSession
from app.security import hash_password, hash_token, new_session_token, verify_password, verify_totp
from app.utils import utc_now

router = APIRouter(prefix="/api/auth", tags=["auth"])

# ── Rate limit: 5 failed logins per IP per 15 minutes ──
MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60
_failed_attempts: dict[str, list[float]] = defaultdict(list)

_DUMMY_HASH = hash_password("timing-protection-dummy")
_setup_lock = asyncio.Lock()


# ── Helpers ────────────────────────────────────────────
def _check_rate_limit(ip: str):
    now = time.monotonic()
    recent = [t for t in _failed_attempts[ip] if now - t < WINDOW_SECONDS]
    _failed_attempts[ip] = recent
    if len(recent) >= MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in 15 minutes.")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _qr_data_uri(text: str) -> str:
    """Draw a QR code as SVG and return it as a data: URI the browser can show in <img>."""
    image = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1)
    buffer = io.BytesIO()
    image.save(buffer)
    return "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode()


async def _user_exists(session) -> bool:
    return bool(await session.scalar(select(func.count()).select_from(User)))


async def _start_session(session, user: User, request: Request, response: Response):
    """Create a login session and set the cookie. Shared by login and setup."""
    token = new_session_token()
    session.add(UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=utc_now() + timedelta(days=settings.session_days),
        user_agent=(request.headers.get("user-agent") or "")[:255],
        ip=_client_ip(request),
    ))
    await session.commit()
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.session_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


# ── First-run setup ────────────────────────────────────
class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    totp_secret: str | None = None
    totp_code: str | None = None


@router.get("/setup")
async def setup_status(session: AsyncSession = Depends(get_session)):
    return {"needs_setup": not await _user_exists(session)}


@router.post("/setup/totp")
async def setup_totp(username: str = "MailHub", session: AsyncSession = Depends(get_session)):
    if await _user_exists(session):
        raise HTTPException(status_code=403, detail="Setup is already complete")
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="MailHub")
    return {"secret": secret, "qr": _qr_data_uri(uri)}


@router.post("/setup", status_code=201)
async def setup(
    body: SetupRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    async with _setup_lock:
        if await _user_exists(session):
            raise HTTPException(status_code=403, detail="Setup is already complete")

        if body.totp_secret:
            try:
                valid = verify_totp(body.totp_secret, body.totp_code or "")
            except (binascii.Error, ValueError):
                valid = False
            if not valid:
                raise HTTPException(
                    status_code=400,
                    detail="That code didn't match. Check your authenticator app and try again.",
                )

        user = User(
            username=body.username.strip(),
            password_hash=hash_password(body.password),
            totp_secret_encrypted=encrypt(body.totp_secret) if body.totp_secret else None,
        )
        session.add(user)
        await session.flush()  # gives user.id
        await _start_session(session, user, request, response)

    return {"username": user.username}


# ── Login / logout / me ────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str
    totp: str = ""


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    ip = _client_ip(request)
    _check_rate_limit(ip)

    user = await session.scalar(select(User).where(User.username == body.username))

    if user is None:
        verify_password(_DUMMY_HASH, body.password)
        ok = False
    else:
        ok = verify_password(user.password_hash, body.password)
        if ok and user.totp_secret_encrypted:
            ok = verify_totp(decrypt(user.totp_secret_encrypted), body.totp)

    if not ok:
        _failed_attempts[ip].append(time.monotonic())
        raise HTTPException(status_code=401, detail="Wrong username, password or code")

    _failed_attempts.pop(ip, None)
    await _start_session(session, user, request, response)
    return {"username": user.username}


@router.post("/logout")
async def logout(
    request: Request, response: Response, session: AsyncSession = Depends(get_session)
):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        await session.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        await session.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return {"username": user.username}