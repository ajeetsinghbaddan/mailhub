import asyncio

from sqlalchemy import select

from app.crypto import decrypt
from app.db import SessionLocal, engine
from app.mail import imap
from app.mail.sync import SYNC_ROLES, ensure_folders, sync_folder
from app.models import Account


async def sync_account(account):
    print(f"\n→ {account.email}")
    password = decrypt(account.encrypted_secret)
    client = await asyncio.to_thread(
        imap.connect, account.imap_host, account.imap_port, account.username, password
    )
    try:
        server_folders = await asyncio.to_thread(imap.list_folders, client)
        async with SessionLocal() as session:
            folders = await ensure_folders(session, account, server_folders)
            for folder in folders:
                if folder.role in SYNC_ROLES:
                    count = await sync_folder(session, account, client, folder)
                    print(f"  {folder.name}: {count} new")
    finally:
        await asyncio.to_thread(client.logout)


async def main():
    async with SessionLocal() as session:
        result = await session.scalars(
            select(Account).where(Account.is_active.is_(True), Account.provider == "imap")
        )
        accounts = result.all()

    for account in accounts:
        try:
            await sync_account(account)
        except Exception as exc:
            print(f"  ✗ {account.email} failed: {exc}")


async def run():
    try:
        await main()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())