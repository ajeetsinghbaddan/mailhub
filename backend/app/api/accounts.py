import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.crypto import decrypt, encrypt
from app.db import get_session
from app.mail import imap
from app.models import Account

router = APIRouter(
    prefix="/api/accounts", tags=["accounts"], dependencies=[Depends(current_user)]
)

COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"
CONNECTION_FIELDS = ("imap_host", "imap_port", "username")


class AccountCreate(BaseModel):
    email: str
    display_name: str | None = None
    imap_host: str
    imap_port: int = 993
    smtp_host: str
    smtp_port: int = 465
    username: str | None = None
    password: str
    color: str = Field(default="#3B82F6", pattern=COLOR_PATTERN)


class AccountUpdate(BaseModel):
    display_name: str | None = None
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)
    password: str | None = None
    username: str | None = None
    imap_host: str | None = None
    imap_port: int | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None


async def _test_login(host: str, port: int, username: str, password: str):
    try:
        client = await asyncio.to_thread(imap.connect, host, port, username, password)
        await asyncio.to_thread(client.logout)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not log in: {exc}")


@router.get("")
async def list_accounts(session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(
            Account.id, Account.email, Account.display_name, Account.provider,
            Account.color, Account.is_active, Account.username,
            Account.imap_host, Account.imap_port, Account.smtp_host, Account.smtp_port,
        ).order_by(Account.id)
    )
    return [dict(row._mapping) for row in result]


@router.get("/status")
async def sync_status(request: Request):
    return request.app.state.sync_manager.status()


@router.post("", status_code=201)
async def add_account(
    body: AccountCreate, request: Request, session: AsyncSession = Depends(get_session)
):
    if await session.scalar(select(Account.id).where(Account.email == body.email)):
        raise HTTPException(status_code=409, detail="Account already exists")

    username = body.username or body.email
    await _test_login(body.imap_host, body.imap_port, username, body.password)

    account = Account(
        email=body.email,
        display_name=body.display_name,
        provider="imap",
        imap_host=body.imap_host,
        imap_port=body.imap_port,
        smtp_host=body.smtp_host,
        smtp_port=body.smtp_port,
        username=username,
        encrypted_secret=encrypt(body.password),
        color=body.color,
    )
    session.add(account)
    await session.commit()

    request.app.state.sync_manager.add_account(account)
    return {"id": account.id, "email": account.email}


@router.patch("/{account_id}")
async def update_account(
    account_id: int,
    body: AccountUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    account = await session.get(Account, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")

    changes = body.model_dump(exclude_unset=True)
    new_password = changes.pop("password", None) or None
    changes = {k: v for k, v in changes.items() if v is not None or k == "display_name"}
    if "display_name" in changes:
        changes["display_name"] = (changes["display_name"] or "").strip() or None

    connection_changed = bool(new_password) or any(
        field in changes and changes[field] != getattr(account, field)
        for field in CONNECTION_FIELDS
    )
    if connection_changed:
        await _test_login(
            changes.get("imap_host", account.imap_host),
            changes.get("imap_port", account.imap_port),
            changes.get("username", account.username),
            new_password or decrypt(account.encrypted_secret),
        )

    for field, value in changes.items():
        setattr(account, field, value)
    if new_password:
        account.encrypted_secret = encrypt(new_password)
    await session.commit()

    if connection_changed:
        await request.app.state.sync_manager.restart_account(account)
    return {"ok": True}


@router.delete("/{account_id}", status_code=204)
async def delete_account(
    account_id: int, request: Request, session: AsyncSession = Depends(get_session)
):
    if not await session.scalar(select(Account.id).where(Account.id == account_id)):
        raise HTTPException(status_code=404, detail="Account not found")

    await request.app.state.sync_manager.remove_account(account_id)
    await session.execute(delete(Account).where(Account.id == account_id))
    await session.commit()