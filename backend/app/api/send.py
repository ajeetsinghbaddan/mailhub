import asyncio
import mimetypes
import os
import smtplib
from email.utils import getaddresses

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import current_user
from app.config import settings
from app.crypto import decrypt
from app.db import get_session
from app.mail import actions, smtp
from app.models import Account, Attachment, Folder, Message

router = APIRouter(prefix="/api", tags=["send"], dependencies=[Depends(current_user)])

MAX_TOTAL_BYTES = 18 * 1024 * 1024  # ~24 MB after base64, under Gmail's 25 MB limit


class SendRequest(BaseModel):
    account_id: int
    to: list[str] = Field(min_length=1)
    cc: list[str] = []
    bcc: list[str] = []
    subject: str = Field(default="", max_length=998)
    body: str = ""
    reply_to_message_id: int | None = None
    forward_attachment_ids: list[int] = []


def _parse_addresses(values: list[str]) -> list[tuple[str, str]]:
    parsed = []
    for name, address in getaddresses(values):
        if "@" not in address or " " in address:
            raise HTTPException(status_code=400, detail=f"Invalid email address: {address or name}")
        parsed.append((name, address))
    return parsed


def _clean_filename(name: str | None) -> str:
    """Keep only the base name and printable characters."""
    name = os.path.basename((name or "").replace("\\", "/"))
    name = "".join(ch for ch in name if ch.isprintable())
    return name[:200] or "attachment"


def _too_large():
    return HTTPException(
        status_code=413,
        detail=f"Attachments are too large (max {MAX_TOTAL_BYTES // (1024 * 1024)} MB in total).",
    )


@router.post("/send")
async def send_email(
    request: Request,
    background: BackgroundTasks,
    payload: str = Form(...),
    files: list[UploadFile] | None = File(None),
    session: AsyncSession = Depends(get_session),
):
    # 1. The text fields arrive as one JSON string; validate it like before
    try:
        body = SendRequest.model_validate_json(payload)
    except ValidationError:
        raise HTTPException(status_code=422, detail="Invalid message data")

    account = await session.get(Account, body.account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")

    to = _parse_addresses(body.to)
    cc = _parse_addresses(body.cc)
    bcc = _parse_addresses(body.bcc)

    # 2. Collect attachments, enforcing the total size limit as we go
    attachments: list[tuple[str, str, bytes]] = []
    total = 0

    for upload in files or []:
        data = await upload.read(MAX_TOTAL_BYTES - total + 1)
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise _too_large()
        filename = _clean_filename(upload.filename)
        content_type = upload.content_type or mimetypes.guess_type(filename)[0] or ""
        attachments.append((filename, content_type, data))

    if body.forward_attachment_ids:
        rows = (
            await session.scalars(select(Attachment).where(Attachment.id.in_(body.forward_attachment_ids)))
        ).all()
        for att in rows:
            path = settings.mail_storage_dir / att.path
            if not path.is_file():
                raise HTTPException(status_code=400, detail=f"Original file missing: {att.filename}")
            data = await asyncio.to_thread(path.read_bytes)
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise _too_large()
            attachments.append((_clean_filename(att.filename), att.content_type or "", data))

    # 3. Threading headers when replying
    in_reply_to = references = None
    if body.reply_to_message_id:
        original = await session.get(Message, body.reply_to_message_id)
        if original is not None and original.account_id == account.id:
            in_reply_to = original.message_id_header
            references = original.references_header

    # 4. Build and send
    try:
        message = smtp.build_message(
            from_name=account.display_name,
            from_email=account.email,
            to=to,
            cc=cc,
            subject=body.subject,
            body_text=body.body,
            in_reply_to=in_reply_to,
            references=references,
            attachments=attachments,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid message: {exc}")

    recipients = [address for _, address in to + cc + bcc]
    password = decrypt(account.encrypted_secret)

    try:
        await asyncio.to_thread(smtp.send, account, password, message, recipients)
    except smtplib.SMTPAuthenticationError:
        raise HTTPException(
            status_code=502,
            detail="The mail server rejected the login. Update this account's password in Manage accounts.",
        )
    except smtplib.SMTPRecipientsRefused:
        raise HTTPException(status_code=400, detail="The server refused one or more recipient addresses.")
    except smtplib.SMTPDataError as exc:
        raise HTTPException(status_code=502, detail=f"The server refused the message: {exc.smtp_error.decode(errors='replace')}")
    except (smtplib.SMTPException, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Sending failed: {exc}")

    # 5. After responding: copy to Sent (if needed), then wake the sync
    if not smtp.saves_sent_automatically(account):
        sent_folder = await session.scalar(
            select(Folder).where(Folder.account_id == account.id, Folder.role == "sent").limit(1)
        )
        if sent_folder:
            background.add_task(actions.save_to_sent, account, sent_folder.name, message.as_bytes())
    background.add_task(request.app.state.sync_manager.wake, account.id)

    return {"ok": True, "attachments": len(attachments)}