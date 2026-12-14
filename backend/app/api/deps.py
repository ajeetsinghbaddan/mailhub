from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User, UserSession
from app.security import hash_token
from app.utils import utc_now

COOKIE_NAME = "mailhub_session"


async def current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Not logged in")

    user_session = await session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if user_session is None or user_session.expires_at < utc_now():
        raise HTTPException(status_code=401, detail="Session expired, please log in again")

    user = await session.get(User, user_session.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    return user