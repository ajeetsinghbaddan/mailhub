import re

from sqlalchemy import case, func, or_, select

from app.models import Message, Thread

_MESSAGE_ID = re.compile(r"<[^<>\s]+>")
_SUBJECT_PREFIX = re.compile(r"^\s*((re|fwd?|fw|aw|wg)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)


def clean_subject(subject: str | None) -> str | None:
    """'Re: Fwd: RE: Invoice' -> 'Invoice'"""
    if not subject:
        return None
    return _SUBJECT_PREFIX.sub("", subject).strip() or subject


async def assign_thread(session, message: Message) -> None:
    # 1. Collect every Message-ID this email is connected to
    related = _MESSAGE_ID.findall(message.references_header or "")
    related += _MESSAGE_ID.findall(message.in_reply_to or "")

    conditions = []
    if related:
        # an earlier email in the chain
        conditions.append(Message.message_id_header.in_(related))
    if message.message_id_header:
        # the same email stored in another folder (e.g. Inbox + Sent)
        conditions.append(Message.message_id_header == message.message_id_header)
        # a reply that arrived BEFORE its original
        conditions.append(Message.in_reply_to == message.message_id_header)

    # 2. Look for an existing thread
    thread = None
    if conditions:
        thread_id = await session.scalar(
            select(Message.thread_id)
            .where(
                Message.account_id == message.account_id,
                Message.thread_id.is_not(None),
                or_(*conditions),
            )
            .limit(1)
        )
        if thread_id:
            thread = await session.get(Thread, thread_id)

    # 3. None found: start a new conversation
    if thread is None:
        thread = Thread(
            account_id=message.account_id,
            subject=clean_subject(message.subject),
            message_count=0,
            unread_count=0,
        )
        session.add(thread)
        await session.flush()  # sends the INSERT now so thread.id gets a value

    # 4. Attach the message and update the thread's counters
    message.thread_id = thread.id
    thread.message_count += 1
    if not message.is_read:
        thread.unread_count += 1
    if message.sent_at and (
        thread.last_message_at is None or message.sent_at > thread.last_message_at
    ):
        thread.last_message_at = message.sent_at

async def refresh_thread(session, thread_id: int) -> None:
    """Recalculate a thread's counters after messages were changed, moved or deleted."""
    count, unread, latest = (
        await session.execute(
            select(
                func.count(Message.id),
                func.sum(case((Message.is_read.is_(False), 1), else_=0)),
                func.max(Message.sent_at),
            ).where(Message.thread_id == thread_id)
        )
    ).one()

    thread = await session.get(Thread, thread_id)
    if thread is None:
        return
    if count == 0:
        await session.delete(thread)  # empty conversation → remove it
        return

    thread.message_count = count
    thread.unread_count = int(unread or 0)
    thread.last_message_at = latest        