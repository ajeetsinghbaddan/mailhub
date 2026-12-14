import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import current_user
from app.config import settings
from app.db import get_session
from app.events import bus                      # ← the new line
from app.mail import actions
from app.mail.threads import refresh_thread
from app.models import Account, Attachment, Folder, Message, Thread

router = APIRouter(prefix="/api", tags=["mail"], dependencies=[Depends(current_user)])


# ── Helpers ────────────────────────────────────────────
async def _get_thread_or_404(session, thread_id: int) -> Thread:
    thread = await session.get(Thread, thread_id)
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    return thread


async def _thread_messages(session, thread_id: int, roles: set[str] | None = None):
    """Rows of (message id, uid, is_read, folder name) for a thread."""
    query = (
        select(Message.id, Message.uid, Message.is_read, Folder.name.label("folder_name"))
        .join(Folder, Folder.id == Message.folder_id)
        .where(Message.thread_id == thread_id)
    )
    if roles:
        query = query.where(Folder.role.in_(roles))
    return (await session.execute(query)).all()


async def _folder_by_role(session, account_id: int, role: str) -> Folder:
    folder = await session.scalar(
        select(Folder).where(Folder.account_id == account_id, Folder.role == role).limit(1)
    )
    if folder is None:
        raise HTTPException(status_code=400, detail=f"This account has no {role} folder")
    return folder


# ── Read ───────────────────────────────────────────────
@router.get("/threads")
async def list_threads(
    folder: str = "inbox",
    account_id: int | None = None,
    before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    threads_in_folder = (
        select(Message.thread_id)
        .join(Folder, Folder.id == Message.folder_id)
        .where(Folder.role == folder)
    )
    query = select(Thread).where(Thread.id.in_(threads_in_folder))
    if account_id:
        query = query.where(Thread.account_id == account_id)
    if before:
        query = query.where(Thread.last_message_at < before)
    query = query.order_by(Thread.last_message_at.desc()).limit(limit)

    threads = (await session.scalars(query)).all()

    # Latest message of each thread (for sender + preview)
    latest = {}
    if threads:
        rows = await session.execute(
            select(
                Message.thread_id, Message.from_name, Message.from_email,
                Message.snippet, Message.has_attachments,
            )
            .where(Message.thread_id.in_([t.id for t in threads]))
            .order_by(Message.sent_at)
        )
        for row in rows:
            latest[row.thread_id] = row  # later rows overwrite → newest wins

    items = []
    for t in threads:
        last = latest.get(t.id)
        items.append({
            "id": t.id,
            "account_id": t.account_id,
            "subject": t.subject,
            "message_count": t.message_count,
            "unread_count": t.unread_count,
            "last_message_at": t.last_message_at,
            "from_name": last.from_name if last else None,
            "from_email": last.from_email if last else None,
            "snippet": last.snippet if last else None,
            "has_attachments": last.has_attachments if last else False,
        })

    next_before = items[-1]["last_message_at"] if len(items) == limit else None
    return {"items": items, "next_before": next_before}


@router.get("/threads/{thread_id}")
async def get_thread(thread_id: int, session: AsyncSession = Depends(get_session)):
    thread = await _get_thread_or_404(session, thread_id)
    result = await session.scalars(
        select(Message)
        .where(Message.thread_id == thread_id)
        .options(selectinload(Message.attachments))
        .order_by(Message.sent_at)
    )
    return {
        "id": thread.id,
        "account_id": thread.account_id,
        "subject": thread.subject,
        "messages": [
            {
                "id": m.id,
                "from_name": m.from_name,
                "from_email": m.from_email,
                "to": m.to_addrs,
                "cc": m.cc_addrs,
                "sent_at": m.sent_at,
                "is_read": m.is_read,
                "is_starred": m.is_starred,
                "body_html": m.body_html,
                "body_text": m.body_text,
                "attachments": [
                    {"id": a.id, "filename": a.filename, "content_type": a.content_type,
                     "size": a.size, "content_id": a.content_id}
                    for a in m.attachments
                ],
            }
            for m in result.all()
        ],
    }


@router.get("/attachments/{attachment_id}")
async def download_attachment(attachment_id: int, session: AsyncSession = Depends(get_session)):
    attachment = await session.get(Attachment, attachment_id)
    if attachment is None:
        raise HTTPException(status_code=404, detail="Attachment not found")

    path = settings.mail_storage_dir / attachment.path
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing on disk")

    return FileResponse(
        path,
        filename=attachment.filename or "attachment",
        media_type=attachment.content_type or "application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


# ── Actions ────────────────────────────────────────────
class MessageUpdate(BaseModel):
    is_read: bool | None = None
    is_starred: bool | None = None


@router.patch("/messages/{message_id}")
async def update_message(
    message_id: int,
    body: MessageUpdate,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(
            select(Message.uid, Message.thread_id, Message.account_id, Folder.name.label("folder_name"))
            .join(Folder, Folder.id == Message.folder_id)
            .where(Message.id == message_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Message not found")

    changes = body.model_dump(exclude_none=True)
    if not changes:
        return {"ok": True}

    await session.execute(update(Message).where(Message.id == message_id).values(**changes))
    if row.thread_id:
        await refresh_thread(session, row.thread_id)
    await session.commit()

    account = await session.get(Account, row.account_id)
    items = [(row.folder_name, row.uid)]
    if "is_read" in changes:
        background.add_task(actions.set_flag, account, items, b"\\Seen", changes["is_read"])
    if "is_starred" in changes:
        background.add_task(actions.set_flag, account, items, b"\\Flagged", changes["is_starred"])
    return {"ok": True}


@router.post("/threads/{thread_id}/read")
async def mark_thread_read(
    thread_id: int, background: BackgroundTasks, session: AsyncSession = Depends(get_session)
):
    thread = await _get_thread_or_404(session, thread_id)
    unread = [r for r in await _thread_messages(session, thread_id) if not r.is_read]
    if not unread:
        return {"updated": 0}

    await session.execute(
        update(Message).where(Message.id.in_([r.id for r in unread])).values(is_read=True)
    )
    await refresh_thread(session, thread_id)
    await session.commit()

    account = await session.get(Account, thread.account_id)
    background.add_task(
        actions.set_flag, account, [(r.folder_name, r.uid) for r in unread], b"\\Seen", True
    )
    return {"updated": len(unread)}


async def _move_thread(session, background, thread_id: int, from_roles: set[str] | None, to_role: str):
    thread = await _get_thread_or_404(session, thread_id)
    destination = await _folder_by_role(session, thread.account_id, to_role)
    rows = await _thread_messages(session, thread_id, roles=from_roles)
    if not rows:
        return {"moved": 0}

    await session.execute(delete(Message).where(Message.id.in_([r.id for r in rows])))
    await refresh_thread(session, thread_id)
    await session.commit()

    account = await session.get(Account, thread.account_id)
    background.add_task(
        actions.move, account, [(r.folder_name, r.uid) for r in rows], destination.name
    )
    return {"moved": len(rows)}


@router.post("/threads/{thread_id}/archive")
async def archive_thread(
    thread_id: int, background: BackgroundTasks, session: AsyncSession = Depends(get_session)
):
    return await _move_thread(session, background, thread_id, from_roles={"inbox"}, to_role="archive")


@router.post("/threads/{thread_id}/trash")
async def trash_thread(
    thread_id: int, background: BackgroundTasks, session: AsyncSession = Depends(get_session)
):
    return await _move_thread(session, background, thread_id, from_roles=None, to_role="trash")


@router.get("/events")
async def events(request: Request):
    queue = bus.subscribe()

    async def stream():
        try:
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )    