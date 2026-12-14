import asyncio
from datetime import datetime, timezone

from sqlalchemy import delete, select

from app.mail import imap
from app.mail.parser import parse_email
from app.mail.storage import save_attachment, save_raw_email
from app.mail.threads import assign_thread
from app.models import Attachment, Folder, Message

SYNC_ROLES = {"inbox", "sent"}
LIMIT_PER_FOLDER = 200


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def ensure_folders(session, account, server_folders):
    result = await session.scalars(select(Folder).where(Folder.account_id == account.id))
    rows = {f.name: f for f in result.all()}

    for name, role in server_folders:
        if name not in rows:
            folder = Folder(account_id=account.id, name=name[:255], role=role)
            session.add(folder)
            rows[name] = folder

    await session.commit()
    return list(rows.values())


async def sync_folder(session, account, client, folder) -> int:
    """Download new emails in one folder. Returns how many were new."""
    uidvalidity = await asyncio.to_thread(imap.open_folder, client, folder.name)

    if folder.uidvalidity is not None and folder.uidvalidity != uidvalidity:
        await session.execute(delete(Message).where(Message.folder_id == folder.id))
        folder.last_seen_uid = 0

    fetched = await asyncio.to_thread(
        imap.fetch_new, client, folder.last_seen_uid, LIMIT_PER_FOLDER
    )
    fetched.sort(key=lambda item: item["uid"])  # oldest first → better threading

    for item in fetched:
        parsed = parse_email(item["raw"])
        attachments = parsed.pop("attachments")

        message = Message(
            account_id=account.id,
            folder_id=folder.id,
            uid=item["uid"],
            is_read=b"\\Seen" in item["flags"],
            is_starred=b"\\Flagged" in item["flags"],
            size=item["size"],
            raw_path=save_raw_email(account.id, item["raw"]),
            attachments=[
                Attachment(
                    filename=a["filename"][:500],
                    content_type=a["content_type"][:255],
                    content_id=a["content_id"][:255] if a["content_id"] else None,
                    size=len(a["data"]),
                    path=save_attachment(account.id, a["data"]),
                )
                for a in attachments
            ],
            **parsed,
        )
        session.add(message)
        await assign_thread(session, message)

    folder.uidvalidity = uidvalidity
    if fetched:
        folder.last_seen_uid = max(item["uid"] for item in fetched)
    folder.last_synced_at = utc_now()

    await session.commit()
    return len(fetched)